export interface UserProfile {
  id: string;
  email: string;
  name: string;
  city: string;
  address: string;
  diet: "veg" | "jain" | "eggetarian" | "nonveg" | string;
  allergens: string[];
  default_budget: number;
}

export interface CartItem {
  dish_id: string;
  name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  restaurant_id?: string;
  restaurant_name?: string;
}

export interface CartGroup {
  restaurant: {
    id: string;
    name: string;
    city: string;
    is_open: boolean;
    distance_km: number;
  };
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  total: number;
  eta_mins: number;
}

export interface CartSummary {
  empty: boolean;
  restaurant: {
    id: string;
    name: string;
    city: string;
    is_open: boolean;
    distance_km: number;
  } | null;
  restaurant_count?: number;
  groups?: CartGroup[];
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  total: number;
  eta_mins: number;
  budget: number;
  over_budget: boolean;
  requires_high_value_confirm: boolean;
}

export interface ToolCallTrace {
  name: string;
  args: Record<string, unknown>;
  result: Record<string, unknown>;
  ok: boolean;
  error_code?: string | null;
  duration_ms: number;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  delivery_address: string;
  cart: CartSummary;
  requires_high_value_confirm: boolean;
  high_value_threshold: number;
  message: string;
}

export interface OrderEvent {
  status: string;
  note: string;
  timestamp: string;
}

export interface Order {
  order_id: string;
  restaurant_id: string;
  restaurant_name: string;
  delivery_address: string;
  items: { dish_id: string; name: string; quantity: number; unit_price: number; line_total: number }[];
  subtotal: number;
  delivery_fee: number;
  total: number;
  eta_mins: number;
  status: string;
  status_updated_at: string;
  created_at: string;
  events: OrderEvent[];
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  tools?: ToolCallTrace[];
  preview?: OrderPreview | null;
}

export interface SuggestionDish {
  dish_id: string;
  name: string;
  restaurant_id: string;
  restaurant_name: string;
  cuisine: string;
  price: number;
  eta_mins: number;
  spice_level: number;
  veg_type: string;
  jain_friendly: boolean;
  rating: number;
  reason: string;
}

export interface SuggestionsResponse {
  meal_slot: string;
  meal_label: string;
  city: string;
  greeting: string;
  weather: {
    available: boolean;
    mood: string;
    label: string;
    temp_c: number | null;
    icon: string;
  };
  dishes: SuggestionDish[];
  quick_prompts: string[];
}

export const ALL_ALLERGENS = ["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"];
export const ALL_CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
export const ALL_DIETS = [
  { value: "veg", label: "Vegetarian" },
  { value: "jain", label: "Jain" },
  { value: "eggetarian", label: "Eggetarian" },
  { value: "nonveg", label: "Non-Veg" },
];
