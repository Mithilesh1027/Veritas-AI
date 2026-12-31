import { useQuery } from "@tanstack/react-query";
import { api } from "../services/api";

export const useSystemStatus = () =>
  useQuery({ queryKey: ["system-status"], queryFn: api.systemStatus, retry: false, refetchInterval: 30_000 });
