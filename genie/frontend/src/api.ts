import axios from "axios";

const API_BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

export const api = axios.create({
  baseURL: API_BASE,
  headers: { "Content-Type": "application/json" },
});

export function setAuthToken(token: string | null) {
  if (token) {
    api.defaults.headers.common["Authorization"] = `Bearer ${token}`;
  } else {
    delete api.defaults.headers.common["Authorization"];
  }
}

export interface ToolTrace {
  tool: string;
  args: Record<string, unknown>;
}

export interface CartItem {
  id: string;
  dish_id: string;
  dish_name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
}

export interface CartResponse {
  cart_id: string | null;
  restaurant_id: string | null;
  restaurant_name: string | null;
  items: CartItem[];
  total: number;
  budget_status: {
    exceeds_user_budget: boolean;
    requires_high_value_approval: boolean;
    user_budget: number;
    total: number;
  };
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  restaurant_id: string;
  restaurant_name: string;
  items: Omit<CartItem, "id">[];
  total: number;
  requires_high_value_approval: boolean;
}

export interface OrderRecord {
  id: string;
  restaurant_id: string;
  status: string;
  total: number;
  created_at: string;
  items: CartItem[];
  events: { status: string; created_at: string }[];
}