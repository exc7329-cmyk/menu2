(function () {
  "use strict";
  var KEY = "cart";
  var cart = {};
  try { cart = JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { cart = {}; }

  function save() { try { localStorage.setItem(KEY, JSON.stringify(cart)); } catch (e) {} }
  function totalCount() { var n = 0, k; for (k in cart) n += cart[k]; return n; }
  function btn(id) { return document.querySelector('.add-btn[data-id="' + id + '"]'); }
  function overlay(id) { return document.getElementById(id); }
  function show(el) { if (el) el.hidden = false; }
  function hide(el) { if (el) el.hidden = true; }

  // Табы админки
  var tabs = document.querySelectorAll(".tab");
  if (tabs.length) {
    tabs.forEach(function (t) {
      t.addEventListener("click", function () {
        tabs.forEach(function (x) { x.classList.remove("active"); });
        t.classList.add("active");
        document.querySelectorAll(".tabpane").forEach(function (p) {
          p.hidden = p.id !== t.dataset.tab;
        });
      });
    });
  }

  // Корзина
  var bar = document.getElementById("cartbar");
  function refreshBar() {
    if (!bar) return;
    var n = totalCount(), total = 0, id;
    for (id in cart) {
      var b = btn(id);
      if (b) total += Number(b.dataset.price) * cart[id];
    }
    bar.hidden = n === 0;
    var c = document.getElementById("cart-count");
    var t = document.getElementById("cart-total");
    if (c) c.textContent = n;
    if (t) t.textContent = total;
  }

  function renderCart() {
    var box = document.getElementById("cart-items");
    var empty = document.getElementById("cart-empty");
    if (!box) return;
    box.innerHTML = "";
    var ids = Object.keys(cart);
    empty.hidden = ids.length > 0;
    ids.forEach(function (id) {
      var b = btn(id);
      var name = b ? b.dataset.name : "Блюдо";
      var price = b ? Number(b.dataset.price) : 0;
      var row = document.createElement("div");
      row.className = "cart-row";
      var nm = document.createElement("span");
      nm.className = "cart-name"; nm.textContent = name;
      var qty = document.createElement("span");
      qty.className = "cart-qty";
      var minus = document.createElement("button");
      minus.className = "mini"; minus.dataset.minus = id; minus.textContent = "\u2212";
      var num = document.createElement("span"); num.textContent = cart[id];
      var plus = document.createElement("button");
      plus.className = "mini"; plus.dataset.plus = id; plus.textContent = "+";
      qty.appendChild(minus); qty.appendChild(num); qty.appendChild(plus);
      var sum = document.createElement("span");
      sum.className = "cart-sum"; sum.textContent = price * cart[id] + " \u20BD";
      row.appendChild(nm); row.appendChild(qty); row.appendChild(sum);
      box.appendChild(row);
    });
  }

  var cartItems = document.getElementById("cart-items");
  if (cartItems) {
    cartItems.addEventListener("click", function (e) {
      var t = e.target;
      if (t.dataset.plus) { cart[t.dataset.plus] = (cart[t.dataset.plus] || 0) + 1; }
      else if (t.dataset.minus) {
        cart[t.dataset.minus] = (cart[t.dataset.minus] || 0) - 1;
        if (cart[t.dataset.minus] <= 0) delete cart[t.dataset.minus];
      } else return;
      save(); renderCart(); refreshBar();
    });
  }

  document.querySelectorAll(".add-btn").forEach(function (b) {
    b.addEventListener("click", function () {
      cart[b.dataset.id] = (cart[b.dataset.id] || 0) + 1;
      save(); refreshBar();
      b.classList.add("pulse");
      setTimeout(function () { b.classList.remove("pulse"); }, 250);
    });
  });

  var openCart = document.getElementById("open-cart");
  if (openCart) openCart.addEventListener("click", function () {
    renderCart(); show(overlay("cart-overlay"));
  });

  document.querySelectorAll("[data-close]").forEach(function (b) {
    b.addEventListener("click", function () { hide(b.closest(".overlay")); });
  });
  document.querySelectorAll("[data-close-clear]").forEach(function (b) {
    b.addEventListener("click", function () {
      cart = {}; save(); refreshBar();
      hide(b.closest(".overlay"));
    });
  });

  var sendBtn = document.getElementById("send-order");
  if (sendBtn) sendBtn.addEventListener("click", function () {
    var ids = Object.keys(cart);
    if (!ids.length) return;
    var payload = {
      items: ids.map(function (id) { return { id: Number(id), qty: cart[id] }; }),
      table: document.getElementById("order-table").value.trim(),
      name: document.getElementById("order-name").value.trim(),
      comment: document.getElementById("order-comment").value.trim()
    };
    sendBtn.disabled = true;
    fetch("/order", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    }).then(function (r) { return r.json(); }).then(function (data) {
      sendBtn.disabled = false;
      if (data && data.ok) {
        hide(overlay("cart-overlay"));
        show(overlay("thanks-overlay"));
      } else {
        alert("Не удалось отправить заказ, попробуйте ещё раз");
      }
    }).catch(function () {
      sendBtn.disabled = false;
      alert("Нет связи с сервером, попробуйте ещё раз");
    });
  });

  var callBtn = document.getElementById("call-waiter");
  if (callBtn) callBtn.addEventListener("click", function () {
    callBtn.disabled = true;
    fetch("/call-waiter", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ table: "" })
    }).then(function () {
      callBtn.disabled = false;
      show(overlay("waiter-overlay"));
    }).catch(function () {
      callBtn.disabled = false;
      alert("Нет связи с сервером, попробуйте ещё раз");
    });
  });

  refreshBar();
})();
