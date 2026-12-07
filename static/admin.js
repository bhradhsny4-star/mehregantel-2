const $ = (s, root=document) => root.querySelector(s);
const $$ = (s, root=document) => [...root.querySelectorAll(s)];
const money = v => new Intl.NumberFormat('fa-IR').format(Number(v||0)) + ' تومان';
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const titles = {dashboard:'نمای کلی',products:'کالاها و انبار',customers:'مشتریان',loyalty:'باشگاه مشتریان',siteEditor:'ویرایش ظاهر فروشگاه',repairs:'تعمیرات',sales:'فروش حضوری',expenses:'هزینه‌ها',orders:'سفارش‌های اینترنتی',sms:'پیامک‌ها'};
let currentPage = 'dashboard';
let cachedProducts = [];

async function api(url, options={}) {
  const opts = {...options, headers:{'Content-Type':'application/json', ...(options.headers||{})}};
  const res = await fetch(url, opts);
  let data = {};
  try { data = await res.json(); } catch (_) {}
  if (!res.ok) {
    if (res.status === 401) showLogin();
    throw new Error(data.detail || 'خطا در ارتباط با سرور');
  }
  return data;
}
function showNotice(message, error=false) {
  const n = $('#notice'); n.textContent = message; n.classList.remove('hidden','error');
  if (error) n.classList.add('error');
  window.clearTimeout(showNotice.timer); showNotice.timer = window.setTimeout(()=>n.classList.add('hidden'), 5000);
}
function showLogin() { $('#appView').classList.add('hidden'); $('#loginView').classList.remove('hidden'); }
function showApp() { $('#loginView').classList.add('hidden'); $('#appView').classList.remove('hidden'); }
function empty(text='هنوز اطلاعاتی ثبت نشده است.') { return `<div class="empty">${text}</div>`; }
function table(headers, rows) {
  if (!rows.length) return empty();
  return `<div class="table-wrap"><table><thead><tr>${headers.map(x=>`<th>${x}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
}
function formCard(title, inner, submit='ثبت اطلاعات') { return `<div class="form-card"><h3>${title}</h3><form class="form-stack" id="dataForm">${inner}<button class="btn primary" type="submit">${submit}</button></form></div>`; }
function fileToDataUrl(file) { return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result||''));reader.onerror=()=>reject(new Error('خواندن فایل عکس انجام نشد.'));reader.readAsDataURL(file);}); }

async function navigate(page) {
  currentPage = page;
  $$('#mainNav .nav-link').forEach(b=>b.classList.toggle('active', b.dataset.page===page));
  $('#pageTitle').textContent = titles[page];
  $('#pageContent').innerHTML = '<div class="loading">در حال بارگذاری…</div>';
  try {
    const renderers = {dashboard:renderDashboard,products:renderProducts,customers:renderCustomers,loyalty:renderLoyalty,siteEditor:renderSiteEditor,repairs:renderRepairs,sales:renderSales,expenses:renderExpenses,orders:renderOrders,sms:renderSms};
    await renderers[page]();
  } catch (e) { showNotice(e.message, true); $('#pageContent').innerHTML = empty('بارگذاری اطلاعات انجام نشد. دوباره تلاش کنید.'); }
}

async function renderDashboard() {
  const d = await api('/api/admin/summary');
  $('#pageContent').innerHTML = `
    <div class="stats-grid">
      <div class="stat-card"><div class="stat-top"><span>فروش ثبت‌شده</span><span class="stat-icon">↗</span></div><div class="stat-value">${money(d.revenue)}</div><div class="stat-note">فروش حضوری و سفارش‌های پرداخت‌شده</div></div>
      <div class="stat-card"><div class="stat-top"><span>مشتریان</span><span class="stat-icon">♙</span></div><div class="stat-value">${money(d.customers).replace(' تومان','')}</div><div class="stat-note">پرونده‌های ثبت‌شده</div></div>
      <div class="stat-card"><div class="stat-top"><span>تعمیرات باز</span><span class="stat-icon">⌁</span></div><div class="stat-value">${money(d.repairs_open).replace(' تومان','')}</div><div class="stat-note">در انتظار تحویل یا تکمیل</div></div>
      <div class="stat-card"><div class="stat-top"><span>سفارش‌های باز</span><span class="stat-icon">▤</span></div><div class="stat-value">${money(d.orders_open).replace(' تومان','')}</div><div class="stat-note">سفارش‌های در جریان</div></div>
    </div>
    <div class="dashboard-grid">
      <div class="panel"><h3>دسترسی سریع</h3><div class="quick-grid">
        <button class="quick-action" data-jump="sales"><strong>＋ ثبت فروش حضوری</strong><span>فروش‌هایی که در دفتر نوشته‌اید</span></button>
        <button class="quick-action" data-jump="repairs"><strong>⌁ ثبت تعمیر جدید</strong><span>ثبت مشتری و جزئیات تعمیر</span></button>
        <button class="quick-action" data-jump="products"><strong>▣ ثبت کالا</strong><span>افزودن جنس و موجودی انبار</span></button>
        <button class="quick-action" data-jump="expenses"><strong>◈ ثبت هزینه</strong><span>هزینه‌های خرید و مغازه</span></button>
      </div></div>
      <div class="panel"><h3>وضعیت مالی ثبت‌شده</h3><div class="stat-value">${money(d.difference)}</div><p class="muted small-text">فروش ثبت‌شده منهای بهای خرید کالا و هزینه‌های ثبت‌شده؛ رقم تقریبی است و هزینه ارسال، مالیات و دستمزد تعمیرات را پوشش نمی‌دهد.</p><div class="hint-box">${d.low_stock ? `توجه: موجودی ${money(d.low_stock).replace(' تومان','')} کالا به ۳ عدد یا کمتر رسیده است.` : 'موجودی کالاها در وضعیت هشدار کمبود نیست.'}<br>هر شب از بخش «پشتیبان اطلاعات» نسخه پشتیبان بگیرید.</div></div>
    </div>`;
  $$('[data-jump]').forEach(b=>b.addEventListener('click',()=>navigate(b.dataset.jump)));
}

async function renderProducts() {
  cachedProducts = await api('/api/admin/products');
  const rows = cachedProducts.map(p=>`<tr><td><strong>${esc(p.name)}</strong><div class="muted">${esc(p.category)}</div></td><td>${money(p.price)}</td><td>${money(p.cost_price)}</td><td><span class="pill ${p.stock<=3?'gold':'green'}">${money(p.stock).replace(' تومان','')} عدد</span></td><td><div class="row-actions"><button class="btn outline small" data-edit-product="${p.id}">ویرایش</button><button class="btn danger small" data-delete-product="${p.id}">حذف</button></div></td></tr>`);
  const form = formCard('افزودن یا ویرایش کالا', `
    <input type="hidden" name="id" id="productId">
    <label>نام کالا<input name="name" required placeholder="مثلاً گلس آیفون ۱۳"></label>
    <div class="form-grid"><label>دسته‌بندی<input name="category" placeholder="گلس، قاب، شارژر…"></label><label>موجودی اولیه / فعلی<input name="stock" type="number" min="0" value="0" required></label><label>قیمت فروش (تومان)<input name="price" type="number" min="0" required></label><label>قیمت خرید (تومان)<input name="cost_price" type="number" min="0" value="0"></label></div>
    <label>توضیحات<textarea name="description" placeholder="توضیح کوتاه محصول"></textarea></label>
    <label>آدرس عکس محصول (اختیاری)<input name="image_url" placeholder="https://…"></label><label>یا انتخاب عکس از دستگاه<input name="image_file" type="file" accept="image/png,image/jpeg,image/webp"></label><div class="muted small-text">فرمت PNG، JPG یا WebP؛ حداکثر ۲ مگابایت.</div>`, 'ذخیره کالا');
  $('#pageContent').innerHTML = `<div class="section-head"><h2>مدیریت کالاها</h2><span class="pill">${money(cachedProducts.length).replace(' تومان','')} کالا</span></div><div class="content-grid">${form}<div class="table-card"><h3>فهرست کالاها</h3>${table(['نام کالا','قیمت فروش','قیمت خرید','موجودی','عملیات'], rows)}</div></div>`;
  $('#dataForm').addEventListener('submit', async e=>{
    e.preventDefault(); const f=new FormData(e.currentTarget); const v=Object.fromEntries([...f.entries()].filter(([key])=>key!=='image_file'));
    try {
      const imageFile=f.get('image_file');
      if(imageFile && imageFile.size){
        if(imageFile.size>2*1024*1024) throw new Error('حجم عکس باید کمتر از ۲ مگابایت باشد.');
        const upload=await api('/api/admin/upload-image',{method:'POST',body:JSON.stringify({data_url:await fileToDataUrl(imageFile),kind:'product'})});
        v.image_url=upload.url;
      }
      await api('/api/admin/products',{method:'POST',body:JSON.stringify({...v,id:v.id?Number(v.id):null,price:Number(v.price),cost_price:Number(v.cost_price||0),stock:Number(v.stock||0)})});
      showNotice('کالا ذخیره شد.'); await renderProducts();
    } catch(err){showNotice(err.message,true);}
  });
  $$('[data-edit-product]').forEach(b=>b.addEventListener('click',()=>{const p=cachedProducts.find(x=>x.id===Number(b.dataset.editProduct));const f=$('#dataForm');Object.entries({id:p.id,name:p.name,category:p.category,stock:p.stock,price:p.price,cost_price:p.cost_price,description:p.description,image_url:p.image_url}).forEach(([k,v])=>f.elements[k].value=v??'');f.elements.image_file.value='';window.scrollTo({top:0,behavior:'smooth'});}));
  $$('[data-delete-product]').forEach(b=>b.addEventListener('click',async()=>{if(!confirm('این کالا از فروشگاه و فهرست فعال حذف شود؟'))return;try{await api('/api/admin/products/'+b.dataset.deleteProduct,{method:'DELETE'});showNotice('کالا حذف شد.');await renderProducts();}catch(e){showNotice(e.message,true);}}));
}

async function renderCustomers() {
  const data = await api('/api/admin/customers');
  const rows = data.map(c=>`<tr data-customer-search="${esc(((c.display_name||'')+' '+(c.name||'')).toLowerCase())}"><td><strong>👑 ${esc(c.display_name||c.name)}</strong><div class="muted">نام ثبت‌شده: ${esc(c.name)} · ${esc(c.phone)}</div></td><td><span class="pill">👑 ${esc(c.loyalty_tier||'تازه‌وارد')}</span></td><td>${money(c.purchases_count||0).replace(' تومان','')} خرید · ${money(c.repairs_count||0).replace(' تومان','')} تعمیر</td><td>${esc(c.city||'—')}</td><td>${c.marketing_consent?'<span class="pill green">رضایت پیامک دارد</span>':'<span class="pill gold">رضایت پیامک ندارد</span>'}</td><td>${esc(c.notes||'—')}</td></tr>`);
  const form = formCard('ثبت مشتری جدید', `<div class="form-grid"><label>نام مشتری<input name="name" required></label><label>شماره موبایل<input name="phone" required placeholder="09…"></label><label>شهر<input name="city"></label><label>کدپستی<input name="postal_code"></label></div><label>آدرس<textarea name="address"></textarea></label><label>یادداشت<textarea name="notes" placeholder="مدل گوشی، نکته مهم و…"></textarea></label><label class="checkbox-row"><input type="checkbox" name="marketing_consent"> مشتری با دریافت پیامک تبلیغاتی موافقت کرده است.</label>`, 'ذخیره مشتری');
  $('#pageContent').innerHTML=`<div class="section-head"><h2>پرونده مشتریان</h2><span class="pill">${money(data.length).replace(' تومان','')} مشتری</span></div><div class="content-grid">${form}<div class="table-card"><h3>مشتریان ثبت‌شده</h3><input id="customerSearch" placeholder="جست‌وجوی مشتری با نام و نام خانوادگی…" style="margin-bottom:12px">${table(['مشتری','رتبه','سابقه','شهر','وضعیت پیامک','یادداشت'],rows)}</div></div>`;
  $('#dataForm').addEventListener('submit',async e=>{e.preventDefault();const f=new FormData(e.currentTarget);const v=Object.fromEntries(f.entries());try{await api('/api/admin/customers',{method:'POST',body:JSON.stringify({...v,marketing_consent:f.has('marketing_consent')})});showNotice('پرونده مشتری ذخیره شد.');await renderCustomers();}catch(err){showNotice(err.message,true);}});
  $('#customerSearch').addEventListener('input', e=>{const query=e.target.value.trim().toLowerCase();$$('[data-customer-search]').forEach(row=>row.classList.toggle('hidden', !row.dataset.customerSearch.includes(query)));});
}


async function renderLoyalty() {
  const response = await api('/api/admin/loyalty');
  const tiers = response.tiers || [];
  $('#pageContent').innerHTML = `
    <div class="section-head"><h2>تنظیم رتبه‌ها و مزایای مشتریان</h2><span class="pill">قابل ویرایش توسط مدیریت</span></div>
    <div class="hint-box" style="margin-bottom:14px">معیارهای فعلی، مقادیر پیشنهادی اولیه هستند و می‌توانید هرکدام را تغییر دهید. خرید فقط از فروش‌های ثبت‌شده و سفارش‌های تحویل‌شده محاسبه می‌شود؛ تعمیر فقط پس از ثبت وضعیت «تحویل‌شده» محاسبه می‌شود. ارزش هدیه را وارد کنید تا مشتری بتواند آن را به اعتبار تخفیف تبدیل کند.</div>
    <form id="loyaltyForm" class="loyalty-grid">
      ${tiers.map((t,i)=>`<div class="form-card loyalty-tier" data-tier="${i}">
        <div class="loyalty-tier-head"><span class="tier-crown">♛</span><strong>سطح ${i+1}</strong></div>
        <label>نام رتبه<input data-field="name" value="${esc(t.name)}" required></label>
        <div class="form-grid"><label>حداقل تعداد خرید<input data-field="min_purchases" type="number" min="0" value="${Number(t.min_purchases||0)}"></label><label>حداقل تعمیر تحویل‌شده<input data-field="min_repairs" type="number" min="0" value="${Number(t.min_repairs||0)}"></label></div>
        <label>تخفیف دائمی این رتبه (درصد)<input data-field="discount_percent" type="number" min="0" max="100" value="${Number(t.discount_percent||0)}"></label>
        <label>هدیه هنگام رسیدن به این رتبه<input data-field="reward_title" value="${esc(t.reward_title||'')}" placeholder="مثلاً یک گلس رایگان"></label>
        <label>ارزش هدیه برای تبدیل به تخفیف (تومان)<input data-field="reward_value" type="number" min="0" value="${Number(t.reward_value||0)}"></label>
      </div>`).join('')}
      <div class="loyalty-save-row"><button class="btn primary" type="submit">ذخیره تنظیمات باشگاه مشتریان</button><span class="muted small-text">تغییرات برای ارتقاهای بعدی اعمال می‌شوند.</span></div>
    </form>`;
  $('#loyaltyForm').addEventListener('submit', async e=>{
    e.preventDefault();
    const updated = $$('.loyalty-tier').map(card=>{
      const get = name => card.querySelector(`[data-field="${name}"]`).value;
      return {name:get('name'),min_purchases:Number(get('min_purchases')||0),min_repairs:Number(get('min_repairs')||0),discount_percent:Number(get('discount_percent')||0),reward_title:get('reward_title'),reward_value:Number(get('reward_value')||0)};
    });
    try { await api('/api/admin/loyalty',{method:'PUT',body:JSON.stringify({tiers:updated})}); showNotice('تنظیمات باشگاه مشتریان ذخیره شد.'); await renderLoyalty(); }
    catch(err){ showNotice(err.message,true); }
  });
}


async function renderSiteEditor() {
  $('#pageContent').innerHTML = `
    <div class="section-head"><h2>ویرایش مستقیم صفحه فروشگاه</h2><span class="pill green">فقط مدیریت</span></div>
    <div class="hint-box" style="margin-bottom:14px">پیش‌نمایش زیر همان صفحه‌ای است که مشتری می‌بیند. روی عنوان‌ها و متن‌ها کلیک کنید و همان‌جا تغییر دهید؛ پس از خارج شدن از متن، تغییر ذخیره می‌شود. برای تغییر عکس بنر یا عکس محصولات، روی دکمه تغییر عکس بزنید. قیمت‌ها، پرداخت‌ها و سوابق مالی از این صفحه قابل ویرایش نیستند.</div>
    <div class="store-editor-frame-wrap"><iframe class="store-editor-frame" src="/?editor=1" title="پیش‌نمایش زنده فروشگاه"></iframe></div>`;
}

async function renderRepairs() {
  const data=await api('/api/admin/repairs');
  const repairStatuses=['دریافت‌شده','در حال تعمیر','آماده تحویل','تحویل‌شده','لغوشده'];
  const rows=data.map(r=>`<tr><td><strong>${esc(r.customer_name)}</strong><div class="muted">${esc(r.customer_phone)}</div></td><td>${esc(r.phone_model||'—')}</td><td>${esc(r.issue)}</td><td>${esc(r.part||'—')}</td><td>${money(r.amount)}</td><td><select class="compact-select" data-repair-status="${r.id}">${repairStatuses.map(s=>`<option ${r.status===s?'selected':''}>${s}</option>`).join('')}</select><button class="btn primary small" data-save-repair="${r.id}">ذخیره</button></td></tr>`);
  const form=formCard('ثبت تعمیر جدید',`<div class="form-grid"><label>نام مشتری<input name="customer_name" required></label><label>شماره مشتری<input name="customer_phone" required></label><label>مدل گوشی<input name="phone_model" placeholder="مثلاً Samsung A52"></label><label>قطعه تعویض‌شده<input name="part" placeholder="مثلاً ال‌سی‌دی"></label><label class="field-full">شرح مشکل<input name="issue" required placeholder="علت مراجعه"></label><label class="field-full">کار انجام‌شده<input name="work_done" placeholder="شرح تعمیر"></label><label>هزینه تعمیر (تومان)<input name="amount" type="number" min="0" value="0"></label><label>وضعیت<select name="status"><option>دریافت‌شده</option><option>در حال تعمیر</option><option>آماده تحویل</option><option>تحویل‌شده</option><option>لغوشده</option></select></label></div><div class="hint-box">برای ساخت پیش‌نویس پیامک هدیه گلس پس از تعویض ال‌سی‌دی، رضایت پیامک مشتری باید قبلاً در پرونده او ثبت شده باشد. پیامک به‌صورت خودکار ارسال نمی‌شود.</div>`,'ثبت تعمیر');
  $('#pageContent').innerHTML=`<div class="section-head"><h2>سوابق تعمیرات</h2><span class="pill">${money(data.length).replace(' تومان','')} تعمیر</span></div><div class="content-grid">${form}<div class="table-card"><h3>فهرست تعمیرات</h3>${table(['مشتری','مدل گوشی','مشکل','قطعه','هزینه','وضعیت'],rows)}</div></div>`;
  $('#dataForm').addEventListener('submit',async e=>{e.preventDefault();const v=Object.fromEntries(new FormData(e.currentTarget).entries());v.amount=Number(v.amount||0);try{const r=await api('/api/admin/repairs',{method:'POST',body:JSON.stringify(v)});showNotice(r.sms_draft_created?'تعمیر ثبت شد و پیش‌نویس پیامک با توجه به رضایت مشتری ساخته شد.':'تعمیر ثبت شد.');await renderRepairs();}catch(err){showNotice(err.message,true);}});
  $$('[data-save-repair]').forEach(b=>b.addEventListener('click',async()=>{const id=b.dataset.saveRepair;try{await api(`/api/admin/repairs/${id}`,{method:'PATCH',body:JSON.stringify({status:$(`[data-repair-status="${id}"]`).value})});showNotice('وضعیت تعمیر به‌روز شد.');await renderRepairs();}catch(err){showNotice(err.message,true);}}));
}

async function renderSales() {
  cachedProducts=await api('/api/admin/products');
  const sales=await api('/api/admin/sales');
  const options=cachedProducts.map(p=>`<option value="${p.id}">${esc(p.name)} — ${money(p.price)} (موجودی ${p.stock})</option>`).join('');
  const rows=sales.map(s=>{let items=[];try{items=JSON.parse(s.items_json)}catch(_){}return `<tr><td>${esc(s.customer_name||'مشتری حضوری')}</td><td>${esc(items.map(i=>`${i.name} × ${i.quantity}`).join('، '))}</td><td>${money(s.total)}<div class="muted">تخفیف رتبه: ${money(s.loyalty_discount||0)} · اعتبار هدیه: ${money(s.reward_discount||0)}</div></td><td>${esc((s.created_at||'').replace('T',' ').slice(0,16))}</td></tr>`});
  const form=formCard('ثبت فروش حضوری از روی دفتر',`<div class="form-grid"><label>نام مشتری (اختیاری)<input name="customer_name" placeholder="مشتری حضوری"></label><label>شماره مشتری (اختیاری)<input name="customer_phone" placeholder="09…"></label><label class="field-full">کالا<select name="product_id" required>${options||'<option value="">ابتدا کالا ثبت کنید</option>'}</select></label><label>تعداد<input name="quantity" type="number" min="1" value="1" required></label><label>یادداشت<input name="note" placeholder="مثلاً فروش نقدی"></label></div><div class="hint-box">با ثبت فروش، موجودی کالا کم می‌شود. اگر شماره تلفن مشتری در پرونده‌اش ثبت شده باشد، تخفیف رتبه و اعتبار هدیه انتخاب‌شده به‌صورت خودکار محاسبه می‌شود. برای چند قلم، هر قلم را جداگانه ثبت کنید.</div>`,'ثبت فروش و کسر از انبار');
  $('#pageContent').innerHTML=`<div class="section-head"><h2>ثبت فروش‌های مغازه</h2><span class="pill">${money(sales.length).replace(' تومان','')} فاکتور</span></div><div class="content-grid">${form}<div class="table-card"><h3>فروش‌های ثبت‌شده</h3>${table(['مشتری','اقلام','مبلغ','تاریخ ثبت'],rows)}</div></div>`;
  $('#dataForm').addEventListener('submit',async e=>{e.preventDefault();const v=Object.fromEntries(new FormData(e.currentTarget).entries());v.product_id=Number(v.product_id);v.quantity=Number(v.quantity);try{const r=await api('/api/admin/sales',{method:'POST',body:JSON.stringify(v)});showNotice(`فروش ثبت شد؛ تخفیف رتبه و هدیه: ${money((r.loyalty_discount||0)+(r.reward_discount||0))}.`);await renderSales();}catch(err){showNotice(err.message,true);}});
}

async function renderExpenses() {
  const data=await api('/api/admin/expenses');
  const rows=data.map(x=>`<tr><td><strong>${esc(x.title)}</strong><div class="muted">${esc(x.category)}</div></td><td>${money(x.amount)}</td><td>${esc(x.note||'—')}</td><td>${esc((x.created_at||'').replace('T',' ').slice(0,16))}</td></tr>`);
  const form=formCard('ثبت هزینه مغازه',`<label>عنوان هزینه<input name="title" required placeholder="مثلاً خرید لوازم جانبی"></label><div class="form-grid"><label>دسته‌بندی<input name="category" placeholder="خرید کالا، اجاره، حمل…"></label><label>مبلغ (تومان)<input name="amount" type="number" min="1" required></label></div><label>توضیحات<textarea name="note"></textarea></label>`,'ثبت هزینه');
  $('#pageContent').innerHTML=`<div class="section-head"><h2>هزینه‌ها</h2></div><div class="content-grid">${form}<div class="table-card"><h3>هزینه‌های ثبت‌شده</h3>${table(['عنوان','مبلغ','یادداشت','تاریخ'],rows)}</div></div>`;
  $('#dataForm').addEventListener('submit',async e=>{e.preventDefault();const v=Object.fromEntries(new FormData(e.currentTarget).entries());v.amount=Number(v.amount);try{await api('/api/admin/expenses',{method:'POST',body:JSON.stringify(v)});showNotice('هزینه ثبت شد.');await renderExpenses();}catch(err){showNotice(err.message,true);}});
}

async function renderOrders() {
  const data=await api('/api/admin/orders');
  const statusOptions=['ثبت‌شده؛ پرداخت هنگام تحویل','در انتظار پرداخت','در حال آماده‌سازی','تحویل به پست','تحویل‌شده','لغوشده'];
  const paymentOptions=['در انتظار اتصال درگاه','پرداخت هنگام تحویل','پرداخت‌شده','ناموفق','عودت‌شده'];
  const rows=data.map(o=>`<tr><td><strong>${esc(o.order_number)}</strong><div class="muted">${esc((o.created_at||'').replace('T',' ').slice(0,16))}</div></td><td><strong>${esc(o.customer_name)}</strong><div class="muted">${esc(o.customer_phone)}</div><div class="muted">${esc(o.city)}، ${esc(o.address)}</div></td><td>${esc((o.items||[]).map(i=>`${i.name} × ${i.quantity}`).join('، '))}</td><td>${money(o.total)}<div class="muted">تخفیف رتبه: ${money(o.loyalty_discount||0)} · اعتبار هدیه: ${money(o.reward_discount||0)}</div><div class="muted">${esc(o.payment_method)}</div></td><td><select class="compact-select" data-order-status="${o.id}">${statusOptions.map(s=>`<option ${o.status===s?'selected':''}>${s}</option>`).join('')}</select><select class="compact-select" data-order-payment="${o.id}">${paymentOptions.map(s=>`<option ${o.payment_status===s?'selected':''}>${s}</option>`).join('')}</select><input class="compact-input" data-order-shipping="${o.id}" type="number" min="0" value="${Number(o.shipping||0)}" placeholder="هزینه ارسال (تومان)"><input class="compact-input" data-order-track="${o.id}" value="${esc(o.tracking_code)}" placeholder="کد رهگیری پست"><button class="btn primary small" data-save-order="${o.id}">ذخیره وضعیت</button></td></tr>`);
  $('#pageContent').innerHTML=`<div class="section-head"><h2>پیگیری سفارش‌های فروشگاه</h2><span class="pill">${money(data.length).replace(' تومان','')} سفارش</span></div><div class="table-card"><h3>سفارش‌های ثبت‌شده</h3>${table(['شماره سفارش','مشتری و نشانی','محصولات','مبلغ و روش','وضعیت و رهگیری'],rows)}</div><style>.compact-select,.compact-input{display:block;margin:4px 0;padding:7px;font-size:10px;min-width:150px}.compact-input{width:150px}</style>`;
  $$('[data-save-order]').forEach(b=>b.addEventListener('click',async()=>{const id=b.dataset.saveOrder;const status=$(`[data-order-status="${id}"]`).value;const payment_status=$(`[data-order-payment="${id}"]`).value;const tracking_code=$(`[data-order-track="${id}"]`).value;const shipping=Number($(`[data-order-shipping="${id}"]`).value||0);try{await api(`/api/admin/orders/${id}`,{method:'PATCH',body:JSON.stringify({status,payment_status,tracking_code,shipping})});showNotice('اطلاعات سفارش ذخیره شد.');await renderOrders();}catch(e){showNotice(e.message,true);}}));
}

async function renderSms() {
  const data=await api('/api/admin/sms');
  const rows=data.map(s=>`<tr><td><strong>${esc(s.customer_name)}</strong><div class="muted">${esc(s.customer_phone)}</div></td><td>${esc(s.reason)}</td><td><div style="max-width:380px;line-height:2">${esc(s.message)}</div></td><td><span class="pill gold">${esc(s.status)}</span></td></tr>`);
  $('#pageContent').innerHTML=`<div class="section-head"><h2>پیش‌نویس پیامک‌ها</h2><span class="pill">${money(data.length).replace(' تومان','')} پیامک</span></div><div class="hint-box" style="margin-bottom:14px">ارسال پیامک واقعی هنوز فعال نیست. برای فعال‌سازی، باید پنل پیامکی معتبر و کلید API تهیه و به پروژه متصل شود. پیامک تبلیغاتی فقط برای مشتریان دارای رضایت ثبت‌شده ساخته می‌شود.</div><div class="table-card"><h3>پیامک‌های آماده اتصال</h3>${table(['مشتری','علت','متن پیامک','وضعیت'],rows)}</div>`;
}

$('#loginForm').addEventListener('submit',async e=>{e.preventDefault();$('#loginError').textContent='';const f=new FormData(e.currentTarget);try{await api('/api/login',{method:'POST',body:JSON.stringify(Object.fromEntries(f.entries()))});showApp();await navigate('dashboard');}catch(err){$('#loginError').textContent=err.message;}});
$('#mainNav').addEventListener('click',e=>{const b=e.target.closest('[data-page]');if(b)navigate(b.dataset.page);});
$('#logoutBtn').addEventListener('click',async()=>{await api('/api/logout',{method:'POST'});showLogin();});
$('#exportBtn').addEventListener('click',async()=>{try{const data=await api('/api/admin/export');const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='mehregan-backup-'+new Date().toISOString().slice(0,10)+'.json';a.click();URL.revokeObjectURL(url);showNotice('فایل پشتیبان دانلود شد.');}catch(e){showNotice(e.message,true);}});
(async()=>{try{const state=await api('/api/me');if(state.authenticated){showApp();await navigate('dashboard');}else showLogin();}catch(_){showLogin();}})();
