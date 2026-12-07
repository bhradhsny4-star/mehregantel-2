const $ = s => document.querySelector(s);
const money = v => new Intl.NumberFormat('fa-IR').format(Number(v || 0)) + ' تومان';
const fmt = v => new Intl.NumberFormat('fa-IR').format(Number(v || 0));
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let products = [];
let customerProfile = null;
let storeContent = {};
let editorMode = new URLSearchParams(window.location.search).get('editor') === '1';
let adminProductCache = new Map();
let cart = {};
try { cart = JSON.parse(localStorage.getItem('mehregan_cart') || '{}') || {}; } catch (_) { cart = {}; }

async function api(url, options = {}) {
  const response = await fetch(url, { ...options, headers: { 'Content-Type': 'application/json', ...(options.headers || {}) } });
  let data = {};
  try { data = await response.json(); } catch (_) {}
  if (!response.ok) throw new Error(data.detail || 'ارتباط با سرور انجام نشد.');
  return data;
}
function readBrowserFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ''));
    reader.onerror = () => reject(new Error('خواندن فایل عکس انجام نشد.'));
    reader.readAsDataURL(file);
  });
}
async function chooseAndUploadImage(kind, onUploaded) {
  const input = document.createElement('input');
  input.type = 'file'; input.accept = 'image/png,image/jpeg,image/webp';
  input.addEventListener('change', async () => {
    const file = input.files && input.files[0]; if (!file) return;
    if (file.size > 2 * 1024 * 1024) { alert('حجم عکس باید کمتر از ۲ مگابایت باشد.'); return; }
    try {
      const result = await api('/api/admin/upload-image', { method: 'POST', body: JSON.stringify({ data_url: await readBrowserFile(file), kind }) });
      await onUploaded(result.url);
    } catch (error) { alert(error.message); }
  });
  input.click();
}
function saveCart() { localStorage.setItem('mehregan_cart', JSON.stringify(cart)); updateCartCount(); }
function updateCartCount() {
  const count = Object.values(cart).reduce((sum, qty) => sum + Number(qty), 0);
  $('#cartCount').textContent = fmt(count);
}
function filteredProducts() {
  const query = $('#searchInput').value.trim().toLowerCase();
  return products.filter(p => (p.name + ' ' + p.category + ' ' + p.description).toLowerCase().includes(query));
}
function renderProducts() {
  const data = filteredProducts();
  $('#productCount').textContent = `${fmt(data.length)} محصول`;
  if (!data.length) {
    $('#productGrid').innerHTML = '<div class="empty-products">در حال حاضر محصولی برای نمایش ثبت نشده است. کالاها پس از ثبت توسط فروشگاه در همین صفحه نمایش داده می‌شوند.</div>';
    return;
  }
  $('#productGrid').innerHTML = data.map(p => `
    <article class="product-card" data-product-card="${p.id}">
      <div class="product-image">${p.image_url ? `<img src="${esc(p.image_url)}" alt="${esc(p.name)}" loading="lazy" onerror="this.parentElement.textContent='✦'">` : '✦'}</div>
      ${editorMode ? `<button type="button" class="edit-product-image" data-edit-product-image="${p.id}">تغییر عکس</button>` : ''}
      <div class="product-info"><span class="product-category">${esc(p.category)}</span><h3>${esc(p.name)}</h3>
      <div class="product-desc">${esc(p.description || '')}</div><div class="stock-label">موجودی: ${fmt(p.stock)} عدد</div>
      <div class="product-bottom"><span class="price">${money(p.price)}</span><button class="add-cart" data-add="${p.id}">افزودن به سبد</button></div></div>
    </article>`).join('');
  document.querySelectorAll('[data-add]').forEach(button => button.addEventListener('click', () => {
    const product = products.find(x => x.id === Number(button.dataset.add));
    if (!product) return;
    const qty = Number(cart[product.id] || 0);
    if (qty >= product.stock) { alert('تعداد انتخاب‌شده بیشتر از موجودی کالا است.'); return; }
    cart[product.id] = qty + 1; saveCart(); button.textContent = 'اضافه شد ✓';
    setTimeout(() => { if (button.isConnected) button.textContent = 'افزودن به سبد'; }, 900);
  }));
  if (editorMode) enableProductInlineEditing();
}

function applyStoreContent(content) {
  storeContent = content || {};
  Object.entries(storeContent).forEach(([key, value]) => {
    const target = document.querySelector(`[data-content-key="${key}"]`);
    if (target && typeof value === 'string' && value) target.textContent = value;
  });
  const hero = $('#heroImageEditor');
  if (hero && storeContent.hero_image) {
    hero.textContent = '';
    hero.style.backgroundImage = `linear-gradient(135deg, #17131f55, #17131f88), url("${storeContent.hero_image}")`;
    hero.style.backgroundSize = 'cover';
    hero.style.backgroundPosition = 'center';
  }
}
async function saveStoreContent() {
  await api('/api/admin/content', { method: 'PUT', body: JSON.stringify(storeContent) });
}
function enableInlineContentEditing() {
  $('#editorBanner').classList.remove('hidden');
  document.querySelectorAll('[data-content-key]').forEach(element => {
    element.contentEditable = 'true';
    element.classList.add('inline-editable');
    element.title = 'برای ویرایش کلیک کنید؛ پس از خارج شدن ذخیره می‌شود.';
    element.addEventListener('blur', async () => {
      const key = element.dataset.contentKey;
      const value = element.innerText.trim();
      if (storeContent[key] === value || !key) return;
      storeContent[key] = value;
      try { await saveStoreContent(); element.classList.add('inline-saved'); setTimeout(() => element.classList.remove('inline-saved'), 1000); }
      catch (error) { alert(`ذخیره انجام نشد: ${error.message}`); }
    });
  });
  $('#heroImageEditor').classList.add('image-editable');
  $('#heroImageEditor').addEventListener('click', async () => {
    await chooseAndUploadImage('banner', async url => {
      storeContent.hero_image = url;
      await saveStoreContent(); applyStoreContent(storeContent);
    });
  });
}
async function loadEditorProducts() {
  const fullProducts = await api('/api/admin/products');
  adminProductCache = new Map(fullProducts.map(p => [Number(p.id), p]));
}
async function saveEditedProduct(product, field, value) {
  const updated = { ...product, [field]: value };
  await api('/api/admin/products', { method: 'POST', body: JSON.stringify(updated) });
  adminProductCache.set(Number(updated.id), updated);
  const publicItem = products.find(p => Number(p.id) === Number(updated.id));
  if (publicItem) publicItem[field] = updated[field];
}
function enableProductInlineEditing() {
  document.querySelectorAll('[data-product-card]').forEach(card => {
    const id = Number(card.dataset.productCard);
    const product = adminProductCache.get(id);
    if (!product) return;
    const title = card.querySelector('.product-info h3');
    const description = card.querySelector('.product-desc');
    [ [title, 'name'], [description, 'description'] ].forEach(([element, field]) => {
      element.contentEditable = 'true'; element.classList.add('inline-editable');
      element.title = 'برای ویرایش متن کلیک کنید؛ پس از خارج شدن ذخیره می‌شود.';
      element.addEventListener('blur', async () => {
        const value = element.innerText.trim();
        if (!value || value === String(product[field] || '')) return;
        try { await saveEditedProduct(product, field, value); product[field] = value; element.classList.add('inline-saved'); setTimeout(() => element.classList.remove('inline-saved'), 1000); }
        catch (error) { alert(`ذخیره تغییر محصول انجام نشد: ${error.message}`); element.textContent = product[field] || ''; }
      });
    });
  });
  document.querySelectorAll('[data-edit-product-image]').forEach(button => button.addEventListener('click', async () => {
    const id = Number(button.dataset.editProductImage); const product = adminProductCache.get(id); if (!product) return;
    await chooseAndUploadImage('product', async url => {
      await saveEditedProduct(product, 'image_url', url); product.image_url = url; renderProducts();
    });
  }));
}

function cartItems() {
  return Object.entries(cart).map(([id, qty]) => {
    const product = products.find(p => p.id === Number(id));
    return product ? { product, quantity: Number(qty) } : null;
  }).filter(Boolean);
}
function openCart() { renderCart(); $('#cartModal').classList.remove('hidden'); }
function closeCart() { $('#cartModal').classList.add('hidden'); }
function openAccount() { $('#accountModal').classList.remove('hidden'); }
function closeAccount() { $('#accountModal').classList.add('hidden'); }

function setAuthTab(tab) {
  const login = tab === 'login';
  $('#customerLoginForm').classList.toggle('hidden', !login);
  $('#customerRegisterForm').classList.toggle('hidden', login);
  $('#loginTab').classList.toggle('primary', login);
  $('#loginTab').classList.toggle('outline', !login);
  $('#registerTab').classList.toggle('primary', !login);
  $('#registerTab').classList.toggle('outline', login);
}
function updateAccountButton() {
  $('#accountOpen').textContent = customerProfile ? `👑 ${customerProfile.display_name}` : 'ورود / پروفایل';
}
function showCustomerProfile(profile) {
  customerProfile = profile;
  updateAccountButton();
  $('#accountAuthPanel').classList.add('hidden');
  $('#accountProfilePanel').classList.remove('hidden');
  $('#customerProfileForm').elements.display_name.value = profile.display_name || profile.name || '';
  const avatar = profile.avatar_url
    ? `<img src="${esc(profile.avatar_url)}" alt="تصویر پروفایل">`
    : `<span>${esc((profile.display_name || profile.name || 'م').slice(0, 1))}</span>`;
  const next = profile.next_tier;
  let progress = 100;
  if (next) {
    const pNeed = Number(next.min_purchases || 0), rNeed = Number(next.min_repairs || 0);
    const pRate = pNeed ? Math.min(1, profile.activity.purchases / pNeed) : 1;
    const rRate = rNeed ? Math.min(1, profile.activity.repairs / rNeed) : 1;
    progress = Math.round(Math.min(pRate, rRate) * 100);
  }
  $('#customerProfileSummary').innerHTML = `
    <div class="customer-profile-card"><div class="customer-avatar">${avatar}</div><div class="customer-profile-main">
      <div class="customer-name">👑 ${esc(profile.display_name || profile.name)}</div>
      <span class="tier-chip">♛ ${esc(profile.tier?.name || 'تازه‌وارد')}</span>
      <div class="muted small-text">${esc(profile.phone)}</div>
    </div></div>
    <div class="profile-stat-grid"><div><strong>${fmt(profile.activity.purchases)}</strong><span>خرید تکمیل‌شده</span></div><div><strong>${fmt(profile.activity.repairs)}</strong><span>تعمیر تحویل‌شده</span></div><div><strong>${fmt(profile.discount_percent)}٪</strong><span>تخفیف رتبه</span></div></div>
    <div class="tier-progress"><div class="tier-progress-label"><span>${next ? `مسیر رسیدن به ${esc(next.name)}` : 'بالاترین رتبه را داری'}</span><strong>${fmt(progress)}٪</strong></div><div class="tier-progress-track"><span style="width:${progress}%"></span></div></div>`;
  renderRewards(profile.rewards || []);
  loadCustomerOrders();
  if ($('#cartModal') && !$('#cartModal').classList.contains('hidden')) renderCart();
}
function renderRewards(rewards) {
  const content = rewards.length ? rewards.map(reward => {
    let action = '';
    if (reward.status === 'در انتظار انتخاب') {
      action = `<div class="reward-actions"><button class="btn primary small" data-reward-choice="gift" data-reward-id="${reward.id}">دریافت خود هدیه</button><button class="btn outline small" data-reward-choice="discount" data-reward-id="${reward.id}" ${Number(reward.reward_value) <= 0 ? 'disabled title="ارزش هدیه هنوز توسط مدیریت تنظیم نشده"' : ''}>تبدیل به ${money(reward.reward_value)} تخفیف</button></div>`;
    } else if (reward.status === 'هدیه آماده دریافت') action = '<span class="pill green">هدیه آماده دریافت در فروشگاه</span>';
    else if (reward.status === 'اعتبار تخفیف آماده استفاده') action = `<span class="pill green">اعتبار ${money(reward.reward_value)} در خرید بعدی</span>`;
    else action = `<span class="pill">${esc(reward.status)}</span>`;
    return `<div class="reward-row"><div><strong>${esc(reward.reward_title)}</strong><div class="muted small-text">جایزه ارتقا به ${esc(reward.tier_name)} · ${esc((reward.created_at || '').slice(0, 10))}</div></div>${action}</div>`;
  }).join('') : '<div class="empty">هنوز جایزه‌ای در حساب شما ثبت نشده است.</div>';
  $('#customerRewards').innerHTML = `<div class="profile-section-title">جایزه‌های من 🎁</div>${content}`;
  $('#customerRewards').querySelectorAll('[data-reward-choice]').forEach(button => button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      const profile = await api(`/api/customer/rewards/${button.dataset.rewardId}/choose`, { method: 'POST', body: JSON.stringify({ choice: button.dataset.rewardChoice }) });
      showCustomerProfile(profile);
    } catch (error) { alert(error.message); button.disabled = false; }
  }));
}
async function loadCustomerOrders() {
  const target = $('#customerOrders');
  if (!customerProfile) { target.innerHTML = ''; return; }
  try {
    const orders = await api('/api/customer/orders');
    target.innerHTML = `<div class="profile-section-title">سفارش‌های من</div>${orders.length ? orders.map(o => `<div class="customer-order"><strong>${esc(o.order_number)}</strong><span>${money(o.total)}</span><small>${esc(o.status)} · ${esc(o.payment_status)}</small>${o.tracking_code ? `<small>کد رهگیری: ${esc(o.tracking_code)}</small>` : ''}</div>`).join('') : '<div class="empty">هنوز سفارشی ثبت نکرده‌اید.</div>'}`;
  } catch (_) { target.innerHTML = ''; }
}
async function loadProfile() {
  try {
    const state = await api('/api/me');
    if (state.customer_authenticated) showCustomerProfile(await api('/api/customer/profile'));
  } catch (_) { /* no customer session */ }
  updateAccountButton();
  updateCheckoutAccess();
}
function updateCheckoutAccess() {
  const signedIn = Boolean(customerProfile);
  $('#checkoutAccountRequired').classList.toggle('hidden', signedIn);
  $('#checkoutSignedIn').classList.toggle('hidden', !signedIn);
  if (signedIn) {
    const form = $('#checkoutForm');
    form.elements.customer_name.value = customerProfile.name || customerProfile.display_name || '';
    form.elements.customer_phone.value = customerProfile.phone || '';
    form.elements.customer_name.readOnly = true;
    form.elements.customer_phone.readOnly = true;
    form.elements.city.value = customerProfile.city || '';
    form.elements.address.value = customerProfile.address || '';
    form.elements.postal_code.value = customerProfile.postal_code || '';
  }
}
function renderCart() {
  const items = cartItems();
  const area = $('#cartContents');
  $('#checkoutArea').classList.toggle('hidden', !items.length);
  updateCheckoutAccess();
  if (!items.length) { area.innerHTML = '<div class="empty">سبد خرید شما خالی است.</div>'; return; }
  const subtotal = items.reduce((sum, item) => sum + item.product.price * item.quantity, 0);
  area.innerHTML = items.map(item => `
    <div class="cart-line"><div><strong>${esc(item.product.name)}</strong><div class="muted">${money(item.product.price)} × ${fmt(item.quantity)}</div></div>
    <div><strong>${money(item.product.price * item.quantity)}</strong><br><button data-remove="${item.product.id}">حذف یک عدد</button></div></div>`).join('') +
    `<div class="cart-total"><span>جمع کالاها (بدون هزینه ارسال و تخفیف رتبه)</span><span>${money(subtotal)}</span></div>`;
  area.querySelectorAll('[data-remove]').forEach(button => button.addEventListener('click', () => {
    const id = button.dataset.remove; cart[id] = Number(cart[id] || 0) - 1;
    if (cart[id] <= 0) delete cart[id]; saveCart(); renderCart(); renderProducts();
  }));
}

$('#cartOpen').addEventListener('click', openCart);
$('#cartClose').addEventListener('click', closeCart);
$('#cartModal').addEventListener('click', e => { if (e.target === $('#cartModal')) closeCart(); });
$('#searchInput').addEventListener('input', renderProducts);
$('#accountOpen').addEventListener('click', openAccount);
$('#accountClose').addEventListener('click', closeAccount);
$('#accountModal').addEventListener('click', e => { if (e.target === $('#accountModal')) closeAccount(); });
$('#loginTab').addEventListener('click', () => setAuthTab('login'));
$('#registerTab').addEventListener('click', () => setAuthTab('register'));

$('#customerLoginForm').addEventListener('submit', async e => {
  e.preventDefault(); $('#customerLoginError').textContent = '';
  const body = Object.fromEntries(new FormData(e.currentTarget).entries());
  try {
    const result = await api('/api/customer/login', { method: 'POST', body: JSON.stringify(body) });
    showCustomerProfile(result.profile); closeAccount(); renderCart();
  } catch (error) { $('#customerLoginError').textContent = error.message; }
});
$('#customerRegisterForm').addEventListener('submit', async e => {
  e.preventDefault(); $('#customerRegisterError').textContent = '';
  const body = Object.fromEntries(new FormData(e.currentTarget).entries());
  try {
    const result = await api('/api/customer/register', { method: 'POST', body: JSON.stringify(body) });
    showCustomerProfile(result.profile); closeAccount(); renderCart();
  } catch (error) { $('#customerRegisterError').textContent = error.message; }
});
$('#customerProfileForm').addEventListener('submit', async e => {
  e.preventDefault(); $('#profileEditError').textContent = '';
  const display_name = e.currentTarget.elements.display_name.value.trim();
  const file = e.currentTarget.elements.avatar_file.files[0];
  const save = async avatar_data => {
    try { const profile = await api('/api/customer/profile', { method: 'PATCH', body: JSON.stringify({ display_name, avatar_data: avatar_data || '' }) }); showCustomerProfile(profile); }
    catch (error) { $('#profileEditError').textContent = error.message; }
  };
  if (!file) { save(''); return; }
  if (file.size > 2 * 1024 * 1024) { $('#profileEditError').textContent = 'حجم عکس باید کمتر از ۲ مگابایت باشد.'; return; }
  const reader = new FileReader();
  reader.onload = () => save(String(reader.result || ''));
  reader.onerror = () => { $('#profileEditError').textContent = 'خواندن فایل عکس انجام نشد.'; };
  reader.readAsDataURL(file);
});
$('#customerLogout').addEventListener('click', async () => {
  try { await api('/api/customer/logout', { method: 'POST' }); } catch (_) {}
  customerProfile = null; $('#accountProfilePanel').classList.add('hidden'); $('#accountAuthPanel').classList.remove('hidden');
  $('#customerLoginForm').reset(); $('#customerRegisterForm').reset(); updateAccountButton(); updateCheckoutAccess(); renderCart(); setAuthTab('login');
});

$('#checkoutForm').addEventListener('submit', async e => {
  e.preventDefault(); $('#checkoutError').textContent = '';
  if (!customerProfile) { $('#checkoutError').textContent = 'ابتدا وارد حساب مشتری شوید.'; return; }
  const form = new FormData(e.currentTarget); const body = Object.fromEntries(form.entries());
  body.items = cartItems().map(item => ({ product_id: item.product.id, quantity: item.quantity }));
  if (!body.items.length) { $('#checkoutError').textContent = 'سبد خرید خالی است.'; return; }
  const button = e.currentTarget.querySelector('button[type="submit"]'); button.disabled = true; button.textContent = 'در حال ثبت سفارش…';
  try {
    const data = await api('/api/store/orders', { method: 'POST', body: JSON.stringify(body) });
    cart = {}; saveCart(); $('#checkoutSignedIn').classList.add('hidden');
    $('#cartContents').innerHTML = `<div class="success-box"><strong>سفارش شما ثبت شد.</strong><br>شماره سفارش: ${esc(data.order_number)}<br>جمع اولیه: ${money(data.subtotal)}<br>تخفیف رتبه: ${money(data.loyalty_discount)}<br>اعتبار هدیه: ${money(data.reward_discount)}<br>مبلغ نهایی: ${money(data.total)}<br>${esc(data.message)}<br><br><small>سفارش در بخش «سفارش‌های من» پروفایل هم ثبت شده است.</small></div>`;
    await loadProfile(); renderProducts();
  } catch (error) { $('#checkoutError').textContent = error.message; }
  finally { button.disabled = false; button.textContent = 'ثبت سفارش'; }
});

(async () => {
  updateCartCount();
  try {
    const contentUrl = editorMode ? '/api/admin/content' : '/api/store/content';
    const contentResponse = await fetch(contentUrl);
    if (contentResponse.ok) {
      applyStoreContent(await contentResponse.json());
      if (editorMode) {
        try { await loadEditorProducts(); enableInlineContentEditing(); }
        catch (_) { editorMode = false; $('#editorBanner').classList.add('hidden'); }
      }
    } else if (editorMode) { editorMode = false; $('#editorBanner').classList.add('hidden'); }
  } catch (_) { editorMode = false; }
  try { const response = await fetch('/api/store/products'); if (!response.ok) throw new Error('خطا'); products = await response.json(); renderProducts(); }
  catch (_) { $('#productGrid').innerHTML = '<div class="empty-products">دریافت محصولات انجام نشد. صفحه را دوباره بارگذاری کنید.</div>'; }
  await loadProfile();
})();
