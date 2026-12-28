from fastapi import APIRouter, HTTPException

from db.products_db import fetch_products_list

router = APIRouter(tags=["products"])


# GET /products - list active products for the retailer app
@router.get("/products")
def list_products():
    try:
        return fetch_products_list()
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))
