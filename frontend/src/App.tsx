import { Navigate, Route, Routes } from 'react-router-dom';
import { LoadingScreen } from './components/LoadingScreen';
import { ProtectedRoute } from './components/ProtectedRoute';
import { useAuth } from './context/AuthContext';
import { HOME_BY_ROLE } from './lib/roles';
import { AdminHomePage } from './pages/AdminHomePage';
import { DonorAskPage } from './pages/DonorAskPage';
import { DonorHomePage } from './pages/DonorHomePage';
import { HospitalHomePage } from './pages/HospitalHomePage';
import { HospitalRequestPage } from './pages/HospitalRequestPage';
import { LoginPage } from './pages/LoginPage';
import { AdminCommunityPage } from './pages/AdminCommunityPage';
import { AwarenessPage } from './pages/AwarenessPage';
import { CommunityPage } from './pages/CommunityPage';
import { ComponentsPage } from './pages/ComponentsPage';
import { HospitalCampsPage } from './pages/HospitalCampsPage';
import { HospitalStockRequestPage } from './pages/HospitalStockRequestPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { RegisterPage } from './pages/RegisterPage';
import { RequestMapPage } from './pages/RequestMapPage';
import { ShareableRequestPage } from './pages/ShareableRequestPage';

function HomeRedirect() {
  const { user, loading } = useAuth();
  if (loading) return <LoadingScreen />;
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={HOME_BY_ROLE[user.role]} replace />;
}

// The administrator combines the hospital and supplier desk, so the hospital
// pages accept both the hospital role and the administrator role.
const HOSPITAL_ROLES = ['HOSPITAL', 'ADMIN'] as const;

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<HomeRedirect />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/awareness" element={<AwarenessPage />} />
      <Route path="/community" element={<CommunityPage />} />
      <Route path="/map" element={<RequestMapPage />} />
      <Route path="/requests/:id" element={<ShareableRequestPage />} />
      <Route path="/components" element={<ComponentsPage />} />
      <Route
        path="/hospital/camps"
        element={
          <ProtectedRoute roles={[...HOSPITAL_ROLES]}>
            <HospitalCampsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/community"
        element={
          <ProtectedRoute roles={['ADMIN']}>
            <AdminCommunityPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/donor"
        element={
          <ProtectedRoute roles={['DONOR']}>
            <DonorHomePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/donor/ask/:hospitalId"
        element={
          <ProtectedRoute roles={['DONOR']}>
            <DonorAskPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/hospital"
        element={
          <ProtectedRoute roles={[...HOSPITAL_ROLES]}>
            <HospitalHomePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/hospital/request-blood/:hospitalId"
        element={
          <ProtectedRoute roles={[...HOSPITAL_ROLES]}>
            <HospitalStockRequestPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/hospital/requests/:id"
        element={
          <ProtectedRoute roles={[...HOSPITAL_ROLES]}>
            <HospitalRequestPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin"
        element={
          <ProtectedRoute roles={['ADMIN']}>
            <AdminHomePage />
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
