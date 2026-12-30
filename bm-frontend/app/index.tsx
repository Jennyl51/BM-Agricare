import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Href, Redirect } from 'expo-router';
import { useApp } from '@/components/AppContext';
import { clearSession, getSession } from '@/services/storage';
import { getUserMe } from '@/services/userApi';

// The first screen when the app opens: go home if already logged in, otherwise to login.
export default function Index() {
  const { theme } = useApp();
  const [destination, setDestination] = useState<Href | null>(null);

  useEffect(() => {
    const chooseScreen = async () => {
      const session = await getSession();
      if (!session) return setDestination('/login');
      try {
        await getUserMe();
      } catch (error: any) {
        // 401 means the login expired. For anything else (like no internet), stay logged in.
        if (error?.status === 401) {
          await clearSession();
          return setDestination('/login');
        }
      }
      setDestination(session.role === 'tce' ? '/tce-dashboard' : '/home-retailers');
    };
    chooseScreen().catch(() => setDestination('/login'));
  }, []);

  if (destination) return <Redirect href={destination} />;

  return (
    <View style={[styles.screen, { backgroundColor: theme.bg }]}>
      <Text style={[styles.text, { color: theme.muted }]}>Loading...</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  text: { fontSize: 15, fontWeight: '700' },
});
