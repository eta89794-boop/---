"use strict";

const byId = id => document.getElementById(id);
const legacySections = {"#products": "/products", "#delivery": "/delivery"};
const locale = JSON.parse(byId("site-messages")?.textContent ?? "{}");
const translated = (dictionary, text) => Object.hasOwn(dictionary, text) ? dictionary[text] : text;
const t = (text, values = {}) => translated(locale.messages ?? {}, text).replace(
  /\{(\w+)\}/g, (match, key) => Object.hasOwn(values, key) ? String(values[key]) : match,
);
const catalogText = text => translated(locale.catalog ?? {}, text);
const moneyFormat = new Intl.NumberFormat(document.documentElement.lang === "ru" ? "ru-KZ" : "kk-KZ");
const money = amount => `${moneyFormat.format(amount)} ₸`;
const icon = name => `<i class="icon icon-${name}" aria-hidden="true"></i>`;
const escapeHtml = value => String(value).replace(/[&<>"']/g, char => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
})[char]);

for (const link of document.querySelectorAll(".language-switch a")) {
  link.addEventListener("click", () => {
    const target = new URL(link.href);
    target.searchParams.set("next", location.pathname + location.search + location.hash);
    link.href = target.href;
  });
}

const fieldNames = {
  name: t("Атауы"), username: t("Логин"), display_name: t("Атыңыз"), password: t("Құпиясөз"),
  current_password: t("Қазіргі құпиясөз"), new_password: t("Жаңа құпиясөз"),
  category_id: t("Санат"), price: t("Баға"), quantity: t("Саны"), address: t("Мекенжай"),
  customer: t("Атыңыз"), phone: t("Телефон"), min_price: t("Ең төменгі баға"),
  max_price: t("Ең жоғарғы баға"), description: t("Сипаттама"), farm: t("Шаруашылық")
};

function validationMessage(detail) {
  if (typeof detail === "string") return detail;
  if (!Array.isArray(detail)) return t("Сұранысты қайта жіберіп көріңіз.");
  return detail.map(({ loc, msg, type }) => {
    const field = fieldNames[loc.at(-1)];
    const label = field ? `${field} — ` : "";
    const translations = {
      missing: t("бұл өрісті толтырыңыз."),
      string_too_short: t("мәтін тым қысқа."),
      string_too_long: t("мәтін тым ұзын."),
      string_pattern_mismatch: t("деректер көрсетілген пішімге сәйкес келмейді."),
      int_parsing: t("бүтін сан енгізіңіз."),
      int_from_float: t("бүтін сан енгізіңіз."),
      greater_than: t("берілген шектен үлкен сан енгізіңіз."),
      greater_than_equal: t("сан ең төменгі шектен аз."),
      less_than_equal: t("сан ең жоғарғы шектен асып тұр."),
      literal_error: t("тізімнен жарамды мәнді таңдаңыз."),
      extra_forbidden: t("бұл өріске рұқсат берілмеген.")
    };
    return label + (type === "value_error" ? msg : translations[type] ?? t("енгізілген деректерді тексеріңіз."));
  }).join(" ");
}

async function request(url, options = {}) {
  const { json, ...settings } = options;
  if (json !== undefined) {
    settings.headers = { "Content-Type": "application/json", ...settings.headers };
    settings.body = JSON.stringify(json);
  }
  let response;
  try {
    response = await fetch(url, settings);
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new Error(t("Сұранысты қайта жіберіп көріңіз."));
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const error = new Error(validationMessage(data.detail));
    error.status = response.status;
    throw error;
  }
  return response;
}

async function api(url, options) {
  const response = await request(url, options);
  return response.status === 204 ? null : response.json();
}

function setError(target, error) {
  target.hidden = !error;
  target.textContent = error ? error.message : "";
}

async function runAction(button, errorTarget, action) {
  if (button.disabled) return;
  button.disabled = true;
  setError(errorTarget, null);
  try {
    await action();
  } catch (error) {
    setError(errorTarget, error);
  } finally {
    button.disabled = false;
  }
}

const toast = byId("toast");
let toastTimer;
function notify(message) {
  clearTimeout(toastTimer);
  toast.textContent = message;
  toast.classList.add("is-visible");
  toastTimer = setTimeout(() => toast.classList.remove("is-visible"), 2500);
}

async function copyContact(text) {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Some browsers only allow the selection-based clipboard command.
    }
  }

  const field = document.createElement("textarea");
  field.value = text;
  field.readOnly = true;
  field.className = "visually-hidden";
  const previousFocus = document.activeElement;
  document.body.append(field);
  field.select();
  try {
    return document.execCommand("copy");
  } catch {
    return false;
  } finally {
    field.remove();
    previousFocus?.focus({preventScroll: true});
  }
}

for (const button of document.querySelectorAll("[data-copy-contact]")) {
  button.addEventListener("click", async () => {
    const copied = await copyContact(button.dataset.copyContact);
    notify(copied ? t("Байланыс дерегі көшірілді.") : t("Көшіру мүмкін болмады."));
  });
}

function openLogin() {
  const next = location.pathname + location.search + location.hash;
  location.href = "/login?next=" + encodeURIComponent(next);
}

function nextPage() {
  const next = new URLSearchParams(location.search).get("next");
  if (next?.startsWith("/")) {
    const destination = new URL(next, location.origin);
    if (destination.origin === location.origin) return destination.href;
  }
  return legacySections[location.hash] ?? "/";
}

const catalogForm = byId("catalog-form");
const results = byId("catalog-results");
const favoriteFilter = byId("favorite-filter");
const favoritesKey = "dala-dami-favorites";
let favorites = new Set();
try {
  const stored = JSON.parse(localStorage.getItem(favoritesKey)) ?? [];
  if (Array.isArray(stored)) favorites = new Set(stored.filter(id => Number.isSafeInteger(id) && id > 0));
} catch {
  // The catalog still works without browser storage.
}
let catalogRequest;
let searchTimer;

function refreshHearts() {
  document.querySelectorAll("[data-favorite]").forEach(button => {
    const saved = favorites.has(Number(button.dataset.favorite));
    button.setAttribute("aria-pressed", String(saved));
    button.innerHTML = icon(saved ? "heart-fill" : "heart");
  });
}

async function loadCatalog(page = 1, focus = false) {
  clearTimeout(searchTimer);
  catalogRequest?.abort();
  const errorTarget = byId("catalog-error");
  setError(errorTarget, null);
  if (!catalogForm.checkValidity()) return;
  const query = new URLSearchParams();
  for (const [field, value] of new FormData(catalogForm)) {
    if (value !== "") query.set(field, value);
  }
  if (page > 1) query.set("page", page);
  if (favoriteFilter.getAttribute("aria-pressed") === "true") {
    query.set("favorites_only", "true");
    for (const id of favorites) query.append("saved_ids", id);
  }
  const controller = new AbortController();
  catalogRequest = controller;
  results.setAttribute("aria-busy", "true");
  try {
    const response = await request("/catalog-fragment?" + query, {signal: controller.signal});
    results.innerHTML = await response.text();
    refreshHearts();
    query.delete("saved_ids");
    const suffix = query.size ? "?" + query : "";
    history.replaceState(null, "", catalogForm.getAttribute("action") + suffix + location.hash);
    if (focus) {
      const title = byId("catalog-title");
      title.tabIndex = -1;
      title.focus();
    }
  } catch (error) {
    if (error.status === 401) openLogin();
    else if (error.name !== "AbortError") setError(errorTarget, error);
  } finally {
    if (catalogRequest === controller) results.removeAttribute("aria-busy");
  }
}

if (catalogForm) {
  refreshHearts();
  if (favoriteFilter.getAttribute("aria-pressed") === "true") {
    loadCatalog(Number(new URLSearchParams(location.search).get("page")) || 1);
  }
  if (location.hash === "#product-search") byId("product-search").focus();
  catalogForm.addEventListener("submit", event => {
    event.preventDefault();
    loadCatalog();
  });
  catalogForm.addEventListener("change", () => loadCatalog());
  byId("product-search").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadCatalog, 200);
  });
  favoriteFilter.addEventListener("click", () => {
    const active = favoriteFilter.getAttribute("aria-pressed") === "true";
    favoriteFilter.setAttribute("aria-pressed", String(!active));
    loadCatalog();
  });
  results.addEventListener("click", event => {
    const page = event.target.closest("[data-page]");
    if (page && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
      event.preventDefault();
      loadCatalog(Number(page.dataset.page), true);
    }
    if (event.target.closest("#reset-filters")) {
      for (const name of ["q", "min_price", "max_price"]) catalogForm.elements[name].value = "";
      catalogForm.elements.sort.value = "featured";
      catalogForm.querySelector('[name="category_id"][value=""]').checked = true;
      favoriteFilter.setAttribute("aria-pressed", "false");
      loadCatalog();
    }
    const heart = event.target.closest("[data-favorite]");
    if (!heart) return;
    const id = Number(heart.dataset.favorite);
    if (!favorites.delete(id)) {
      if (favorites.size >= 200) {
        notify(t("Таңдаулыларға 200 өнімге дейін сақтауға болады."));
        return;
      }
      favorites.add(id);
    }
    try {
      localStorage.setItem(favoritesKey, JSON.stringify([...favorites]));
    } catch {
      // Keep the current selection for this page.
    }
    if (favoriteFilter.getAttribute("aria-pressed") === "true") {
      favoriteFilter.focus();
      loadCatalog();
    } else {
      refreshHearts();
    }
  });
}

byId("open-search")?.addEventListener("click", () => {
  if (!catalogForm) {
    location.href = "/products#product-search";
    return;
  }
  byId("products").scrollIntoView();
  byId("product-search").focus({preventScroll: true});
});

if (location.pathname === "/" && legacySections[location.hash]) {
  location.replace(legacySections[location.hash]);
}

const drawer = byId("cart-dialog");
const cartItems = byId("cart-items");
const checkout = byId("checkout-form");
const views = {cart: byId("cart-view"), checkout, success: byId("success-view")};
const titles = {cart: t("Себет"), checkout: t("Тапсырысты рәсімдеу"), success: t("Тапсырыс")};
const blankCart = {items: [], count: 0, subtotal: 0, delivery_fee: 0};
let cart = blankCart;
let cartBusy = false;

function showDrawer(view) {
  for (const [name, section] of Object.entries(views)) section.hidden = name !== view;
  const title = byId("cart-title");
  title.textContent = titles[view];
  if (!drawer.open) drawer.showModal();
  drawer.scrollTop = 0;
  title.focus({preventScroll: true});
}

function updateCart(data) {
  cart = data;
  byId("cart-count").textContent = data.count;
  byId("open-cart").setAttribute("aria-label", t("Себет, өнім саны {count}", {count: data.count}));
  const empty = data.items.length === 0;
  byId("empty-cart").hidden = !empty;
  byId("cart-summary").hidden = empty;
  cartItems.hidden = empty;
  byId("cart-total").textContent = money(data.subtotal);
  cartItems.innerHTML = data.items.map(({product, quantity}) => `
    <article class="cart-item" data-product="${product.id}" data-quantity="${quantity}">
      <img src="${product.image.startsWith("upload-") ? "/product-images/" : "/static/assets/"}${escapeHtml(product.image)}" alt="" width="73" height="66">
      <div>
        <h3>${escapeHtml(catalogText(product.name))}</h3>
        <p>${money(product.price)} / ${escapeHtml(catalogText(product.unit))}</p>
        <div class="quantity">
          <button type="button" data-change="-1" aria-label="${t("Санын азайту")}">${icon("minus")}</button>
          <span>${quantity}</span>
          <button type="button" data-change="1" aria-label="${t("Санын арттыру")}" ${quantity >= 99 ? "disabled" : ""}>${icon("plus")}</button>
          <button class="text-button cart-remove" type="button" data-change="remove">${t("Өшіру")}</button>
        </div>
      </div>
      <strong>${money(product.price * quantity)}</strong>
    </article>`).join("");
}

byId("open-cart")?.addEventListener("click", async () => {
  setError(byId("cart-error"), null);
  try {
    updateCart(await api("/api/cart"));
    showDrawer("cart");
  } catch (error) {
    if (error.status === 401) openLogin();
    else notify(error.message);
  }
});

document.addEventListener("click", async event => {
  const button = event.target.closest("[data-add]");
  if (!button || cartBusy) return;
  cartBusy = true;
  button.disabled = true;
  try {
    updateCart(await api("/api/cart/items", {method: "POST", json: {product_id: Number(button.dataset.add)}}));
    notify(t("Өнім себетке қосылды."));
  } catch (error) {
    if (error.status === 401) openLogin();
    else notify(error.message);
  } finally {
    cartBusy = false;
    button.disabled = false;
  }
});

cartItems?.addEventListener("click", async event => {
  const button = event.target.closest("[data-change]");
  if (!button || cartBusy) return;
  const row = button.closest("[data-product]");
  const {product, quantity} = row.dataset;
  const change = button.dataset.change;
  const nextCount = Number(quantity) + Number(change);
  cartBusy = true;
  await runAction(button, byId("cart-error"), async () => {
    const options = change === "remove" || nextCount < 1
      ? {method: "DELETE"}
      : {method: "PUT", json: {quantity: nextCount}};
    updateCart(await api("/api/cart/items/" + product, options));
    const newButton = cartItems.querySelector(`[data-product="${product}"] [data-change="${change}"]:enabled`);
    (newButton ?? cartItems.querySelector("button") ?? byId("empty-cart").querySelector("button")).focus();
  });
  cartBusy = false;
});

function renderCheckout() {
  const isDelivery = checkout.elements.method.value === "delivery";
  checkout.elements.address.disabled = !isDelivery;
  checkout.elements.address.required = isDelivery;
  byId("address-field").hidden = !isDelivery;
  const fee = isDelivery ? cart.delivery_fee : 0;
  byId("delivery-option-price").textContent = cart.delivery_fee ? money(cart.delivery_fee) : t("Тегін");
  byId("checkout-subtotal").textContent = money(cart.subtotal);
  byId("checkout-delivery").textContent = fee ? money(fee) : t("Тегін");
  byId("checkout-total").textContent = money(cart.subtotal + fee);
}

byId("start-checkout")?.addEventListener("click", () => {
  setError(byId("checkout-error"), null);
  renderCheckout();
  showDrawer("checkout");
});
byId("back-to-cart")?.addEventListener("click", () => showDrawer("cart"));
checkout?.addEventListener("change", event => {
  if (event.target.name === "method") renderCheckout();
});
checkout?.addEventListener("submit", async event => {
  event.preventDefault();
  await runAction(event.submitter, byId("checkout-error"), async () => {
    const json = Object.fromEntries(new FormData(checkout));
    const order = await api("/api/orders", {method: "POST", json});
    updateCart(blankCart);
    checkout.reset();
    byId("order-confirmation").textContent = t("№{id} · {total}. Тапсырыс жеке кабинетте сақталды.", {id: order.id, total: money(order.total)});
    showDrawer("success");
  });
});

drawer?.querySelector("[data-close]").addEventListener("click", () => drawer.close());
drawer?.addEventListener("click", event => {
  if (event.target === drawer) drawer.close();
});
for (const button of drawer?.querySelectorAll("[data-continue]") ?? []) {
  button.addEventListener("click", () => {
    drawer.close();
    location.href = "/products";
  });
}

async function login(data) {
  await api("/api/auth/token", {method: "POST", body: new URLSearchParams(data)});
  location.href = nextPage();
}

document.querySelectorAll('.form-field input[type="password"]').forEach(input => {
  const label = input.closest("label");
  const field = document.createElement("div");
  field.className = "password-field";
  label.replaceWith(field);

  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "password-toggle";
  toggle.innerHTML = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">
    <path d="M2 12Q12 -3 22 12Q12 27 2 12Z"/>
    <circle cx="12" cy="12" r="3"/>
    <path class="eye-slash" d="M4 4L20 20"/>
  </svg>`;
  field.append(label, toggle);

  function setVisible(visible) {
    input.type = visible ? "text" : "password";
    toggle.classList.toggle("is-visible", visible);
    toggle.setAttribute("aria-label", visible ? t("Құпиясөзді жасыру") : t("Құпиясөзді көрсету"));
  }

  setVisible(false);
  toggle.addEventListener("click", () => setVisible(input.type === "password"));
  input.form.addEventListener("reset", () => setVisible(false));
});

const loginForm = byId("login-form");
loginForm?.addEventListener("submit", async event => {
  event.preventDefault();
  await runAction(event.submitter, loginForm.querySelector(".form-error"), () => login(new FormData(loginForm)));
});

const registerForm = byId("register-form");
registerForm?.addEventListener("submit", async event => {
  event.preventDefault();
  await runAction(event.submitter, registerForm.querySelector(".form-error"), async () => {
    const data = Object.fromEntries(new FormData(registerForm));
    await api("/api/auth/register", {method: "POST", json: data});
    await login({username: data.username, password: data.password});
  });
});

byId("logout")?.addEventListener("click", async event => {
  event.target.disabled = true;
  try {
    await api("/api/auth/logout", {method: "POST"});
    location.href = "/login";
  } catch (error) {
    notify(error.message);
    event.target.disabled = false;
  }
});

byId("clear-orders")?.addEventListener("click", async event => {
  if (!window.confirm(t("Тапсырыс тарихын біржола тазалайсыз ба?"))) return;
  const button = event.currentTarget;
  button.disabled = true;
  try {
    await api("/api/orders", {method: "DELETE"});
    location.reload();
  } catch (error) {
    if (error.status === 401) openLogin();
    else notify(error.message);
    button.disabled = false;
  }
});

const themeKey = "dala-dami-theme";
const themeSetting = byId("theme-setting");

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  if (themeSetting) themeSetting.value = theme;
}

try {
  setTheme(localStorage.getItem(themeKey) === "dark" ? "dark" : "light");
} catch {
  setTheme("light");
}

themeSetting?.addEventListener("change", () => {
  const theme = themeSetting.value;
  setTheme(theme);
  try {
    localStorage.setItem(themeKey, theme);
  } catch {
    notify(t("Тақырып тек осы бетке қолданылды."));
  }
});

function bindSettings(id, save) {
  const form = byId(id);
  form?.addEventListener("submit", async event => {
    event.preventDefault();
    const status = form.querySelector(".action-status");
    status.hidden = true;
    await runAction(event.submitter, form.querySelector(".form-error"), async () => {
      try {
        status.textContent = await save(form);
        status.hidden = false;
      } catch (error) {
        if (error.status === 401) openLogin();
        throw error;
      }
    });
  });
}

bindSettings("profile-settings", async form => {
  const json = Object.fromEntries(new FormData(form));
  const profile = await api("/api/auth/me", {method: "PATCH", json});
  form.elements.username.value = profile.username;
  form.elements.display_name.value = profile.display_name;
  return t("Профиль сақталды.");
});

bindSettings("password-settings", async form => {
  const {confirmation, ...json} = Object.fromEntries(new FormData(form));
  if (confirmation !== json.new_password) throw new Error(t("Жаңа құпиясөздер бірдей болуы керек."));
  await api("/api/auth/password", {method: "PUT", json});
  form.reset();
  return t("Құпиясөз өзгертілді.");
});

function adminPath(form) {
  return "/api/admin/" + form.dataset.kind + (form.dataset.id ? "/" + form.dataset.id : "");
}

function catalogSaved(section, message) {
  try { sessionStorage.setItem("dala-dami-admin-status", message); } catch {}
  location.hash = section;
  location.reload();
}

const adminStatus = byId("admin-status") ?? byId("seller-status");
if (adminStatus) {
  try {
    const message = sessionStorage.getItem("dala-dami-admin-status");
    if (message) {
      adminStatus.textContent = message;
      adminStatus.hidden = false;
      notify(message);
      sessionStorage.removeItem("dala-dami-admin-status");
    }
  } catch {}
}

function productUpload(form) {
  const {image, ...data} = Object.fromEntries(new FormData(form));
  if (image.size > 5 * 1024 * 1024) throw new Error(t("Суреттің көлемі 5 МБ-тан аспауы керек."));
  data.price = Number(data.price);
  data.category_id = Number(data.category_id);
  const body = new FormData();
  body.set("data", JSON.stringify(data));
  if (image.size) body.set("image", image);
  return body;
}

for (const input of document.querySelectorAll(".file-picker input[type=file]")) {
  input.addEventListener("change", () => {
    const name = input.closest(".file-picker").querySelector(".file-picker-name");
    name.textContent = input.files[0]?.name ?? name.dataset.empty;
  });
}

for (const form of document.querySelectorAll("[data-admin-form]")) {
  const errorTarget = form.querySelector(".form-error");
  const section = form.dataset.kind === "products" ? "manage-products" : "manage-categories";
  form.addEventListener("submit", async event => {
    event.preventDefault();
    await runAction(event.submitter, errorTarget, async () => {
      const method = form.dataset.id ? "PUT" : "POST";
      if (form.dataset.kind === "products") {
        const path = "/api/admin/product-forms" + (form.dataset.id ? "/" + form.dataset.id : "");
        await api(path, {method, body: productUpload(form)});
      } else {
        await api(adminPath(form), {method, json: Object.fromEntries(new FormData(form))});
      }
      catalogSaved(section, t("Өзгеріс сақталды."));
    });
  });
  form.querySelector("[data-delete]")?.addEventListener("click", async event => {
    if (!window.confirm(t("Осы жазбаны каталогтан жоясыз ба?"))) return;
    await runAction(event.target, errorTarget, async () => {
      await api(adminPath(form), {method: "DELETE"});
      catalogSaved(section, t("Жазба жойылды."));
    });
  });
}

const sellerForm = byId("seller-form");
const sellerCategoryForm = byId("seller-category-form");
sellerCategoryForm?.addEventListener("submit", async event => {
  event.preventDefault();
  const status = sellerCategoryForm.querySelector(".action-status");
  status.hidden = true;
  await runAction(event.submitter, sellerCategoryForm.querySelector(".form-error"), async () => {
    const json = Object.fromEntries(new FormData(sellerCategoryForm));
    const category = await api("/api/seller/categories", {method: "POST", json});
    const categorySelect = sellerForm.elements.category_id;
    categorySelect.add(new Option(category.name, String(category.id)));
    categorySelect.value = String(category.id);
    sellerCategoryForm.reset();
    status.textContent = t("Жаңа санат қосылып, өнім формасында таңдалды.");
    status.hidden = false;
  });
});

sellerForm?.addEventListener("submit", async event => {
  event.preventDefault();
  await runAction(event.submitter, sellerForm.querySelector(".form-error"), async () => {
    await api("/api/seller/submissions", {method: "POST", body: productUpload(sellerForm)});
    catalogSaved("my-submissions", t("Өнім тексеруге жіберілді."));
  });
});

for (const form of document.querySelectorAll("[data-withdraw-form]")) {
  form.addEventListener("submit", async event => {
    event.preventDefault();
    await runAction(event.submitter, form.querySelector(".form-error"), async () => {
      await api("/api/seller/submissions/" + form.dataset.id + "/withdraw", {method: "PUT"});
      const status = form.closest(".submission-card").querySelector(".submission-state");
      status.dataset.state = "withdrawn";
      status.textContent = t("Кері қайтарылды");
      status.tabIndex = -1;
      form.remove();
      status.focus({preventScroll: true});
      notify(t("Өтінім кері қайтарылды."));
    });
  });
}

for (const form of document.querySelectorAll("[data-moderation-form]")) {
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const status = event.submitter.value;
    await runAction(event.submitter, form.querySelector(".form-error"), async () => {
      await api("/api/admin/submissions/" + form.dataset.id, {method: "PUT", json: {status}});
      catalogSaved("manage-submissions", status === "approved" ? t("Өнім каталогқа жарияланды.") : t("Өтінім қабылданбады."));
    });
  });
}
