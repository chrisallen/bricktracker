import { useEffect, useState } from 'react';
import {
  IonApp,
  IonButton,
  IonContent,
  IonHeader,
  IonInput,
  IonItem,
  IonList,
  IonPage,
  IonText,
  IonTitle,
  IonToolbar,
  setupIonicReact,
} from '@ionic/react';
import { getCurrentUser, getHealth, login, logout, type User } from './api';

setupIonicReact();

function App() {
  const [user, setUser] = useState<User | null>(null);
  const [health, setHealth] = useState<string>('checking...');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getHealth()
      .then((res) => setHealth(res.status))
      .catch(() => setHealth('unreachable'));

    getCurrentUser()
      .then(setUser)
      .catch(() => setUser(null));
  }, []);

  const handleLogin = async () => {
    setError(null);
    try {
      const loggedInUser = await login(username, password);
      setUser(loggedInUser);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed');
    }
  };

  const handleLogout = async () => {
    await logout();
    setUser(null);
  };

  return (
    <IonApp>
      <IonPage>
        <IonHeader>
          <IonToolbar>
            <IonTitle>BrickTracker v2</IonTitle>
          </IonToolbar>
        </IonHeader>
        <IonContent className="ion-padding">
          <IonText color="medium">
            <p>Backend health: {health}</p>
          </IonText>

          {user ? (
            <>
              <p>Logged in as {user.username}{user.is_admin ? ' (admin)' : ''}</p>
              <IonButton onClick={handleLogout}>Log out</IonButton>
            </>
          ) : (
            <IonList>
              <IonItem>
                <IonInput
                  label="Username"
                  value={username}
                  onIonInput={(e) => setUsername(e.detail.value ?? '')}
                />
              </IonItem>
              <IonItem>
                <IonInput
                  label="Password"
                  type="password"
                  value={password}
                  onIonInput={(e) => setPassword(e.detail.value ?? '')}
                />
              </IonItem>
              {error && (
                <IonText color="danger">
                  <p>{error}</p>
                </IonText>
              )}
              <IonButton expand="block" onClick={handleLogin}>
                Log in
              </IonButton>
            </IonList>
          )}
        </IonContent>
      </IonPage>
    </IonApp>
  );
}

export default App;
