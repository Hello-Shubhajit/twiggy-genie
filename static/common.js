const $ = (id) => document.getElementById(id);
const token = sessionStorage.getItem("token");

async function api(path, body) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`/api/${path}`, body === undefined ? { headers }
    : { method: "POST", headers, body: JSON.stringify(body) });
  if (res.status === 401 && token) location.href = "/";
  const data = await res.json();
  if (!res.ok) throw Object.assign(new Error(data.message || data.error), { code: data.error });
  return data;
}

function el(tag, text = "", className = "", onclick) {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  if (onclick) node.onclick = onclick;
  return node;
}

function start(value) {
  sessionStorage.clear();
  sessionStorage.setItem("token", value);
  location.href = "/static/menu.html";
}

// Floating Genie chat, shown on every page after login
function genie() {
  const box = el("div", "", "genie");
  box.innerHTML = `<div class="chat" hidden><h2>Genie</h2><div class="minicart"></div><div class="log" aria-live="polite"></div>
    <form><input aria-label="Message" placeholder="Your wish?" required><button>Send</button></form></div>
    <button class="lamp" aria-label="Open Genie">🧞</button>`;
  document.body.append(box);
  const [panel, log, form, input] = [".chat", ".log", "form", "input"].map((s) => box.querySelector(s));
  const say = (text, kind) => { log.append(el("p", text, kind)); log.scrollTop = log.scrollHeight; };
  say("Tell me what you’re craving.", "bot");
  box.querySelector(".lamp").onclick = () => (panel.hidden = !panel.hidden);
  let checkout = null; // the bill waiting for a yes
  const choices = () => {
    const row = el("div");
    for (const word of ["yes", "no"]) row.append(el("button", word === "yes" ? "Yes, go to payment" : "No", "", () => {
      row.remove(); input.value = word; form.requestSubmit();
    }));
    log.append(row);
  };
  sidebar();
  setInterval(sidebar, 5000); // keeps order tracking live
  const cartPanel = async () => {
    const c = await api("cart");
    box.querySelector(".minicart").textContent = c.items.length
      ? `Cart: ${c.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")} (₹${c.total})` : "Cart: empty";
  };
  cartPanel();
  document.addEventListener("cartchange", cartPanel);
  const id = new URLSearchParams(location.search).get("id");
  if (id) { panel.hidden = false; track(id, say); }
  let bubble = null; // the reply being streamed
  form.onsubmit = async (e) => {
    e.preventDefault();
    const message = input.value;
    const send = form.querySelector("button");
    input.value = "";
    if (checkout && /^(yes|y|yes please|haan|confirm|place order)[ .!]*$/i.test(message.trim())) {
      location.href = `/static/payment.html?code=${encodeURIComponent(checkout.promo_code || "")}`;
      return;
    }
    checkout = null;
    send.disabled = true;
    say(message, "user");
    try {
      const res = await fetch("/api/chat", { method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ message }) });
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (let part = await reader.read(); !part.done; part = await reader.read()) {
        buffer += decoder.decode(part.value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop();
        for (const line of lines) {
          const event = JSON.parse(line);
          if (event.usage) continue;
          if (event.delta) {
            if (!bubble) log.append((bubble = el("p", "", "bot")));
            bubble.textContent += event.delta;
            log.scrollTop = log.scrollHeight;
            continue;
          }
          if (event.reply && bubble) { bubble = null; continue; }
          bubble = null;
          if (event.tool) cartPanel();
          if (event.bill) { checkout = event.bill; showBill(log, checkout); choices(); continue; }
          if (event.reply?.includes("yes once more")) choices();
          say(event.tool ? `Using ${event.tool}…` : event.reply, event.tool ? "tool" : "bot");
          const placed = event.reply?.match(/^Order #(\d+) placed/);
          if (placed) location.href = `/static/done.html?id=${placed[1]}`;
        }
      }
      document.dispatchEvent(new Event("cartchange"));
    } catch {
      say("I can’t reach the server. Check the terminal.", "bot");
    }
    send.disabled = false;
  };
}

function showBill(target, b) {
  const rows = [["Items", b.subtotal], [`Discount ${b.promo_code}`, -b.discount],
    ["Delivery", b.delivery_fee], ["Platform fee", b.platform_fee], ["GST (5%)", b.gst], ["To pay", b.payable]];
  const box = el("div", "", "bill");
  box.append(...b.items.map((i) => el("div", `${i.quantity} × ${i.name}`)),
    ...rows.map(([label, amount]) => {
      const row = el("div", "", "line");
      row.append(el("span", label), el("span", `₹${amount}`));
      return row;
    }));
  target.append(box);
}

const OFFERS = ["WELCOME50: ₹50 off orders from ₹199", "TWIGGY10: 10% off (up to ₹100) from ₹299"];

function logout() {
  sessionStorage.clear();
  location.href = "/";
}

async function sidebar() {
  let side = document.querySelector("aside");
  if (!side) document.body.append((side = el("aside")));
  document.body.classList.add("has-side");
  const fail = (e) => ($("msg").textContent = e.message);
  const view = [el("h2", "My account"), el("button", "Log out", "", logout)];
  try {
    const me = await api("me");
    view.push(el("p", me.email), el("p", `${me.diet}, ${me.city}. Budget ₹${me.budget}`),
      el("p", `Address: ${me.address || "not given"}`),
      el("p", `Allergies: ${me.allergens.join(", ") || "none"}`),
      el("h2", "Promo codes"), ...OFFERS.map((o) => el("p", o)));
    const past = await api("history");
    const stages = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];
    const active = past.orders.filter((o) => !["DELIVERED", "CANCELLED"].includes(o.status));
    view.splice(2, 0, el("h2", "Live tracking"),
      ...(active.length ? [] : [el("p", "No order on the way.")]),
      ...active.flatMap((o) => [el("p", `Order #${o.order_id}`),
        ...stages.map((name, n) => el("div",
          `${n <= stages.indexOf(o.status) ? "●" : "○"} ${name.replaceAll("_", " ").toLowerCase()}`))]));
    view.push(el("h2", "My usual"), ...past.usual.map((u) => el("p", `${u.name}, ordered ${u.times}×`)),
      el("h2", "Past orders"), ...(past.orders.length ? [] : [el("p", "No orders yet.")]),
      ...past.orders.map((o) => {
        const box = el("div", "", "past");
        box.append(el("p", `#${o.order_id} ₹${o.total}, ${o.status.replaceAll("_", " ").toLowerCase()}`),
          ...o.items.map((i) => el("div", `${i.quantity} × ${i.name}`)),
          el("button", "Track", "", () => (location.href = `/static/done.html?id=${o.order_id}`)),
          el("button", "Reorder", "", () => api(`orders/${o.order_id}/reorder`, {})
            .then(() => (location.href = "/static/payment.html")).catch(fail)));
        if (o.status === "DELIVERED") for (let n = 1; n <= 5; n++)
          box.append(el("button", n <= o.stars ? "★" : "☆", "star",
            () => api(`orders/${o.order_id}/rate`, { stars: n }).then(sidebar).catch(fail)));
        return box;
      }));
  } catch {
    view.push(el("p", "Couldn’t load your details. Check that routes.py and core.py are the latest."));
  }
  side.replaceChildren(...view);
}

async function track(id, say) {
  const res = await fetch(`/api/orders/${Number(id)}/stream`, { headers: { Authorization: `Bearer ${token}` } });
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  for (let part = await reader.read(); !part.done; part = await reader.read())
    for (const line of decoder.decode(part.value).split("\n").filter(Boolean))
      say(`Order #${id}: ${JSON.parse(line).status.replaceAll("_", " ").toLowerCase()}`, "bot");
}