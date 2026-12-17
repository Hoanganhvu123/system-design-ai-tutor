import { Navigate, useLocation } from "react-router-dom";
import { READING_HOME } from "@/lib/learning-routes";

export default function WatchingPage() {
  const location = useLocation();
  return <Navigate to={`${READING_HOME}${location.search}${location.hash}`} replace />;
}
