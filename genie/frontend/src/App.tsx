import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api, setAuthToken } from "./api";
import type {
  CartResponse,
  OrderPreview,
  OrderRecord,
  ToolTrace,
} from "./api";
import "./App.css";

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  tool_traces?: ToolTrace[];
}

export default function App() {
  // Profile / session state
  const [token, setToken] = useState<string | null>(null);
  const [city, setCity] = useState("Bengaluru");
  const [diet, setDiet] = useState<"veg" | "jain" | "eggetarian" | "nonveg">("veg");
  const [allergens, setAllergens] = useState("peanut");
  const [budget, setBudget] = useState(500);

  // Chat state
  const [threadId, setThreadId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);

  // Cart & order state
  const [cart, setCart] = useState<CartResponse | null>(null);
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [highValueApproved, setHighValueApproved] = useState(false);
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [statusError, setStatusError] = useState<string | null>(null);

  async function refreshCommerceState() {
    try {
      const [cartRes, ordersRes] = await Promise.all([
        api.get<CartResponse>("/api/cart"),
        api.get<OrderRecord[]>("/api/orders"),
      ]);
      setCart(cartRes.data);
      setOrders(ordersRes.data);
    } catch {
      // Ignore if not logged in yet
    }
  }

  async function startSession() {
    setStatusError(null);
    const allergenList = allergens
      .split(",")
      .map((a) => a.trim())
      .filter(Boolean);

    try {
      const res = await api.post<{ token: string }>("/api/eval/token", {
        city,
        diet,
        allergens: allergenList,
        budget: Number(budget),
      });

      setAuthToken(res.data.token);
      setToken(res.data.token);
      setThreadId(null);
      setPreview(null);
      setMessages([
        {
          role: "assistant",
          content: `Session active for **${city}** (${diet}, budget ₹${budget}${
            allergenList.length ? `, avoiding: ${allergenList.join(", ")}` : ""
          }). What would you like to eat?`,
        },
      ]);
      await refreshCommerceState();
    } catch (err: any) {
      setStatusError(
        err?.response?.data?.detail ||
          "Could not connect to backend at http://127.0.0.1:8000. Check that Uvicorn and CORS are running."
      );
    }
  }

  useEffect(() => {
    startSession();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleSend(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!input.trim() || !token || sending) return;

    const userText = input.trim();
    setInput("");
    setStatusError(null);
    setMessages((prev) => [...prev, { role: "user", content: userText }]);
    setSending(true);

    try {
      const res = await api.post<{
        reply: string;
        tool_traces: ToolTrace[];
        thread_id: string;
      }>("/api/chat", {
        message: userText,
        thread_id: threadId,
      });

      setThreadId(res.data.thread_id);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: res.data.reply,
          tool_traces: res.data.tool_traces,
        },
      ]);
      await refreshCommerceState();
    } catch (err: any) {
      setStatusError(err?.response?.data?.detail || "Chat request failed.");
    } finally {
      setSending(false);
    }
  }

  async function updateQty(itemId: string, nextQty: number) {
    setStatusError(null);
    setPreview(null);
    try {
      if (nextQty <= 0) {
        await api.delete(`/api/cart/items/${itemId}`);
      } else {
        await api.patch(`/api/cart/items/${itemId}`, { quantity: nextQty });
      }
      await refreshCommerceState();
    } catch (err: any) {
      setStatusError(err?.response?.data?.detail || "Could not update cart.");
    }
  }

  async function handlePreviewOrder() {
    setStatusError(null);
    setHighValueApproved(false);
    try {
      const res = await api.post<OrderPreview>("/api/orders/preview");
      setPreview(res.data);
    } catch (err: any) {
      setStatusError(err?.response?.data?.detail || "Preview failed.");
    }
  }

  async function handlePlaceOrder() {
    if (!preview) return;
    setStatusError(null);
    try {
      await api.post("/api/orders", {
        confirmation_id: preview.confirmation_id,
        high_value_approved: highValueApproved,
      });
      setPreview(null);
      setHighValueApproved(false);
      await refreshCommerceState();
    } catch (err: any) {
      setStatusError(err?.response?.data?.detail || "Order placement failed.");
    }
  }

  async function handleAdvanceOrder(orderId: string) {
    await api.post(`/api/orders/${orderId}/advance`);
    await refreshCommerceState();
  }

  async function handleCancelOrder(orderId: string) {
    setStatusError(null);
    try {
      await api.post(`/api/orders/${orderId}/cancel`);
      await refreshCommerceState();
    } catch (err: any) {
      setStatusError(err?.response?.data?.detail || "Could not cancel order.");
    }
  }

  return (
    <div className="layout">
      {/* Top Profile / Session Bar */}
      <header className="topbar">
        <div className="brand">Twiggy Genie</div>
        <div className="profile-controls">
          <input
            value={city}
            onChange={(e) => setCity(e.target.value)}
            placeholder="City"
          />
          <select
            value={diet}
            onChange={(e) => setDiet(e.target.value as any)}
          >
            <option value="veg">Veg</option>
            <option value="jain">Jain</option>
            <option value="eggetarian">Eggetarian</option>
            <option value="nonveg">Non-Veg</option>
          </select>
          <input
            value={allergens}
            onChange={(e) => setAllergens(e.target.value)}
            placeholder="Allergens (comma-separated)"
          />
          <input
            type="number"
            value={budget}
            onChange={(e) => setBudget(Number(e.target.value))}
            placeholder="Budget"
            style={{ width: 90 }}
          />
          <button onClick={startSession}>New Profile Session</button>
        </div>
      </header>

      {statusError && <div className="error-banner">{statusError}</div>}

      <main className="grid">
        {/* Left/Center: Genie Chat + Visible MCP Tool Traces */}
        <section className="panel chat-panel">
          <h2>Genie Chat</h2>
          <div className="messages">
            {messages.map((m, idx) => (
              <div key={idx} className={`msg ${m.role}`}>
                <div className="msg-role">
                  {m.role === "user" ? "You" : "Genie"}
                </div>

                {m.tool_traces && m.tool_traces.length > 0 && (
                  <div className="tool-traces">
                    {m.tool_traces.map((t, i) => (
                      <div key={i} className="trace-chip">
                        <strong>MCP: {t.tool}</strong>
                        <code>{JSON.stringify(t.args)}</code>
                      </div>
                    ))}
                  </div>
                )}

                <div className="msg-text">{m.content}</div>
              </div>
            ))}
            {sending && <div className="msg assistant">Genie is thinking...</div>}
          </div>

          <form className="chat-form" onSubmit={handleSend}>
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="e.g. Find spicy veg food under ₹300..."
              disabled={sending || !token}
            />
            <button type="submit" disabled={sending || !token}>
              Send
            </button>
          </form>
        </section>

        {/* Right: Live Cart, Confirmation & Order Tracker */}
        <section className="panel side-panel">
          <h2>Live Cart</h2>
          {!cart || cart.items.length === 0 ? (
            <p className="muted">Your cart is empty. Ask Genie to add dishes.</p>
          ) : (
            <div className="cart-box">
              <div className="restaurant-title">{cart.restaurant_name}</div>
              {cart.items.map((item) => (
                <div key={item.id} className="cart-row">
                  <div>
                    <div>{item.dish_name}</div>
                    <small className="muted">₹{item.unit_price} each</small>
                  </div>
                  <div className="qty-controls">
                    <button onClick={() => updateQty(item.id, item.quantity - 1)}>
                      -
                    </button>
                    <span>{item.quantity}</span>
                    <button onClick={() => updateQty(item.id, item.quantity + 1)}>
                      +
                    </button>
                  </div>
                  <strong>₹{item.line_total}</strong>
                </div>
              ))}

              <div className="cart-total">
                <span>Total</span>
                <strong>₹{cart.total}</strong>
              </div>

              {cart.budget_status.exceeds_user_budget && (
                <div className="warn">
                  Exceeds your ₹{cart.budget_status.user_budget} profile budget.
                </div>
              )}

              <button className="primary-btn" onClick={handlePreviewOrder}>
                Preview Order
              </button>
            </div>
          )}

          {preview && (
            <div className="preview-box">
              <h3>Confirm Order</h3>
              <p>
                <strong>{preview.restaurant_name}</strong> — Total: ₹{preview.total}
              </p>
              <small className="muted">
                Confirmation ID: {preview.confirmation_id.slice(0, 8)}...
              </small>

              {preview.requires_high_value_approval && (
                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={highValueApproved}
                    onChange={(e) => setHighValueApproved(e.target.checked)}
                  />
                  I explicitly approve this order over ₹2,000
                </label>
              )}

              <button
                className="confirm-btn"
                onClick={handlePlaceOrder}
                disabled={preview.requires_high_value_approval && !highValueApproved}
              >
                Confirm & Place Order
              </button>
            </div>
          )}

          <h2 style={{ marginTop: 24 }}>Orders</h2>
          {orders.length === 0 ? (
            <p className="muted">No orders placed yet.</p>
          ) : (
            orders.map((o) => (
              <div key={o.id} className="order-card">
                <div className="order-header">
                  <strong>{o.status}</strong>
                  <span>₹{o.total}</span>
                </div>
                <small className="muted">ID: {o.id.slice(0, 8)}...</small>
                <div className="order-actions">
                  {o.status !== "DELIVERED" && o.status !== "CANCELLED" && (
                    <button onClick={() => handleAdvanceOrder(o.id)}>
                      Advance Status
                    </button>
                  )}
                  {(o.status === "PLACED" || o.status === "ACCEPTED") && (
                    <button onClick={() => handleCancelOrder(o.id)}>
                      Cancel
                    </button>
                  )}
                </div>
              </div>
            ))
          )}
        </section>
      </main>
    </div>
  );
}