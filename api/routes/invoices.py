import uuid

from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from sqlalchemy import text
from typing import Optional, List

from api.routes.database import get_engine
from api.routes.users import get_current_user

router = APIRouter(tags=["invoices"])

REGION = "us-east-2"
SECRET_NAME = "database-2"
engine = get_engine(SECRET_NAME, REGION)

class InvoiceItem(BaseModel):
    product_id: uuid.UUID
    quantity: int
    price: float

class CreateInvoiceRequest(BaseModel):
    items: List[InvoiceItem]
    invoice_photo_url: str
    invoice_timestamp: str

class UpdateInvoiceStatusRequest(BaseModel):
    submission_status: str  # "approved" or "rejected" statuses 
    rejection_reason: Optional[str] = None

def require_retailer(user=Depends(get_current_user)):
    if user.get("user_type") not in ("base", "retailer"):
        raise HTTPException(status_code=403, detail="Retailer access required - Cần quyền retailer")
    return user

def require_tce_or_admin(user=Depends(get_current_user)):
    if user.get("user_type") not in ("tce", "admin"):
        raise HTTPException(status_code=403, detail="TCE or admin access required - Cần quyền TCE hoặc admin")
    return user



# POST /invoices - submit a new invoice
@router.post("/invoices")
def create_invoice(request: CreateInvoiceRequest, user=Depends(require_retailer)):
    if not request.items:
        raise HTTPException(status_code=400, detail="Missing required fields: items - Vui lòng nhập các mặt hàng trong hóa đơn")

    invoice_id = str(uuid.uuid4())
    retailer_id = user["user_id"]
    now = datetime.now(timezone.utc).isoformat()

    try:
        with engine.connect() as conn:
            # Work out totals here so the app can't send its own points.
            total_amount = 0
            total_points = 0
            for item in request.items:
                point_factor = conn.execute(
                    text("SELECT COALESCE(point_factor, 0) FROM products WHERE product_id = :product_id"),
                    {"product_id": str(item.product_id)},
                ).scalar()
                if point_factor is None:
                    raise HTTPException(status_code=400, detail="Product not found - Không tìm thấy sản phẩm")
                total_amount += item.quantity * round(item.price)
                total_points += item.quantity * point_factor

            # The TCE reviews first, so the admin status starts as waiting_tce.
            conn.execute(
                text("""
                    INSERT INTO invoices (invoice_id, retailer_id, photo_url, created_at,
                        status, tce_status, admin_status, total_amount, total_points)
                    VALUES (:invoice_id, :retailer_id, :photo_url, :created_at,
                        'pending', 'pending', 'waiting_tce', :total_amount, :total_points)
                """),
                {
                    "invoice_id": invoice_id,
                    "retailer_id": retailer_id,
                    "photo_url": request.invoice_photo_url,
                    "created_at": now,
                    "total_amount": total_amount,
                    "total_points": total_points,
                },
            )
            for item in request.items:
                conn.execute(
                    text("""
                        INSERT INTO invoice_items (invoice_id, product_id, quantity, price_at_purchase)
                        VALUES (:invoice_id, :product_id, :quantity, :price)
                    """),
                    {
                        "invoice_id": invoice_id,
                        "product_id": str(item.product_id),
                        "quantity": item.quantity,
                        "price": round(item.price),
                    },
                )
            conn.commit()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))

    return {
        "message": "Invoice submitted successfully - Hóa đơn đã được gửi thành công",
        "invoice": {
            "invoice_id": invoice_id,
            "retailer_id": retailer_id,
            "submission_status": "pending",
            "points_awarded": total_points,
            "invoice_photo_url": request.invoice_photo_url,
            "invoice_timestamp": request.invoice_timestamp,
            "items": [item.model_dump() for item in request.items],
        },
    }


# GET /invoices - list invoices (own for retailers, region for TCEs, all for admins)
@router.get("/invoices")
def list_invoices(user=Depends(get_current_user)):
    user_type = user.get("user_type")
    user_id = user["user_id"]

    try:
        with engine.connect() as conn:
            if user_type in ("base", "retailer"):
                # The app only knows these four labels. in_process = TCE approved, waiting on admin.
                result = conn.execute(
                    text("""
                        SELECT invoice_id, retailer_id,
                               created_at AT TIME ZONE 'UTC' AS invoice_timestamp,
                               CASE
                                   WHEN tce_status = 'rejected' OR admin_status = 'rejected' THEN 'rejected'
                                   WHEN admin_status = 'approved' THEN 'completed'
                                   WHEN tce_status = 'approved' THEN 'in_process'
                                   ELSE 'pending'
                               END AS submission_status,
                               photo_url AS invoice_photo_url,
                               COALESCE(total_points, 0) AS points_awarded
                        FROM invoices WHERE retailer_id = :user_id
                        ORDER BY created_at DESC
                    """),
                    {"user_id": user_id},
                )
            elif user_type == "tce":
                result = conn.execute(
                    text("""
                        SELECT i.invoice_id, i.retailer_id,
                               i.created_at AT TIME ZONE 'UTC' AS invoice_timestamp,
                               i.status AS submission_status,
                               i.photo_url AS invoice_photo_url,
                               COALESCE(i.total_points, 0) AS points_awarded
                        FROM invoices i
                        JOIN retailers r ON i.retailer_id = r.user_id
                        WHERE r.assigned_tce_id = :user_id
                        ORDER BY i.created_at DESC
                    """),
                    {"user_id": user_id},
                )
            elif user_type == "admin":
                result = conn.execute(
                    text("""
                        SELECT invoice_id, retailer_id,
                               created_at AT TIME ZONE 'UTC' AS invoice_timestamp,
                               status AS submission_status,
                               photo_url AS invoice_photo_url,
                               COALESCE(total_points, 0) AS points_awarded
                        FROM invoices ORDER BY created_at DESC
                    """)
                )
            else:
                raise HTTPException(status_code=403, detail="Not authorized - Bạn không có quyền truy cập")

            rows = [dict(row) for row in result.mappings()]

            # Attach each invoice's products, since the app shows them in the list.
            invoices_by_id = {}
            for row in rows:
                row["items"] = []
                invoices_by_id[row["invoice_id"]] = row

            items = conn.execute(
                text("""
                    SELECT it.invoice_id, it.product_id, p.product_name AS name,
                           it.quantity, it.price_at_purchase AS price
                    FROM invoice_items it
                    LEFT JOIN products p ON p.product_id = it.product_id
                    WHERE it.invoice_id = ANY(CAST(:invoice_ids AS uuid[]))
                """),
                {"invoice_ids": [str(invoice_id) for invoice_id in invoices_by_id]},
            )
            for item in items.mappings():
                item = dict(item)
                invoices_by_id[item.pop("invoice_id")]["items"].append(item)
        return rows
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


# GET /invoices/:id - get details of a specific invoice
@router.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: str, user=Depends(get_current_user)):
    user_type = user.get("user_type")
    user_id = user["user_id"]

    try:
        with engine.connect() as conn:
            result = conn.execute(
                text("SELECT * FROM invoices WHERE invoice_id = :invoice_id"),
                {"invoice_id": invoice_id},
            )
            invoice = result.mappings().first()
            if not invoice:
                raise HTTPException(status_code=404, detail="Invoice not found - Không kiếm được")

            invoice = dict(invoice)

            # Authorization check
            if user_type in ("base", "retailer") and invoice["retailer_id"] != user_id:
                raise HTTPException(status_code=403, detail="Not authorized to view this invoice - Bạn không có quyền xem hóa đơn này")
            if user_type == "tce":
                tce_check = conn.execute(
                    text("SELECT 1 FROM retailers WHERE user_id = :retailer_id AND assigned_tce_id = :tce_id"),
                    {"retailer_id": invoice["retailer_id"], "tce_id": user_id},
                )
                if not tce_check.first():
                    raise HTTPException(status_code=403, detail="Not authorized to view this invoice - Bạn không có quyền xem hóa đơn này")

            items_result = conn.execute(
                text("SELECT product_id, quantity, price FROM invoice_items WHERE invoice_id = :invoice_id"),
                {"invoice_id": invoice_id},
            )
            invoice["items"] = [dict(row) for row in items_result.mappings()]

        return invoice
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


# PATCH /invoices/:id/status - approve or reject an invoice (TCE and admin only)
@router.patch("/invoices/{invoice_id}/status")
def update_invoice_status(invoice_id: str, request: UpdateInvoiceStatusRequest, user=Depends(require_tce_or_admin)):
    if request.submission_status not in ("approved", "rejected"):
        raise HTTPException(status_code=400, detail="Invalid status: must be 'approved' or 'rejected' - Trạng thái không hợp lệ: phải là 'approved' hoặc 'rejected'")
    if request.submission_status == "rejected" and not request.rejection_reason:
        raise HTTPException(status_code=400, detail="rejection_reason is required when rejecting an invoice - Lý do từ chối là bắt buộc khi từ chối hóa đơn")

    now = datetime.now(timezone.utc).isoformat()

    try:
        with engine.connect() as conn:
            result = conn.execute(
                text("SELECT submission_status FROM invoices WHERE invoice_id = :invoice_id"),
                {"invoice_id": invoice_id},
            )
            invoice = result.mappings().first()
            if not invoice:
                raise HTTPException(status_code=404, detail="Invoice not found - Không kiếm được")
            if invoice["submission_status"] != "pending":
                raise HTTPException(status_code=400, detail="Only pending invoices can be updated - Chỉ có thể cập nhật hóa đơn đang chờ xử lý")

            conn.execute(
                text("""
                    UPDATE invoices
                    SET submission_status = :status,
                        approved_by = :approved_by,
                        approved_at = :approved_at,
                        rejection_reason = :rejection_reason
                    WHERE invoice_id = :invoice_id
                """),
                {
                    "status": request.submission_status,
                    "approved_by": user["user_id"],
                    "approved_at": now,
                    "rejection_reason": request.rejection_reason,
                    "invoice_id": invoice_id,
                },
            )
            conn.commit()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))

    if request.submission_status == "approved":
        return {
            "message": "Invoice approved - Hóa đơn đã được duyệt",
            "invoice_id": invoice_id,
            "submission_status": "approved",
            "approved_by": user["user_id"],
            "approved_at": now,
            "points_awarded": None,  # plug in points logic when it is finalized 
        }
    else:
        return {
            "message": "Invoice rejected - Hóa đơn đã bị từ chối",
            "invoice_id": invoice_id,
            "submission_status": "rejected",
            "rejection_reason": request.rejection_reason,
        }
