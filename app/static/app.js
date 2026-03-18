const toastEl = document.getElementById('toast');
const statsEl = document.getElementById('stats');
const assetTableBodyEl = document.getElementById('assetTableBody');
const licenseListEl = document.getElementById('licenseList');
const categorySelectEl = document.getElementById('categorySelect');
const vendorSelectEl = document.getElementById('vendorSelect');
const locationSelectEl = document.getElementById('locationSelect');
const assetSearchInputEl = document.getElementById('assetSearchInput');
const assetTypeFilterEl = document.getElementById('assetTypeFilter');
const assetStatusFilterEl = document.getElementById('assetStatusFilter');
const assetSortBySelectEl = document.getElementById('assetSortBySelect');
const assetSortOrderSelectEl = document.getElementById('assetSortOrderSelect');
const assetExportBtnEl = document.getElementById('assetExportBtn');
const excelImportFormEl = document.getElementById('excelImportForm');
const excelFileInputEl = document.getElementById('excelFileInput');

let cache = {
  categories: [],
  vendors: [],
  locations: [],
};

const statusLabelMap = {
  in_stock: '재고',
  assigned: '할당됨',
  maintenance: '유지보수',
  retired: '퇴역',
  disposed: '폐기',
};

const assetTypeLabelMap = {
  hardware: '하드웨어',
  software: '소프트웨어',
  subscription: '서브스크립션',
  other: '기타',
};

const assetTypeIconMap = {
  hardware: '🖥️',
  software: '💽',
  subscription: '🔁',
  other: '📦',
};

const licenseStatusLabelMap = {
  active: '사용중',
  expired: '만료',
};

function showToast(message, isError = false) {
  toastEl.textContent = message;
  toastEl.classList.remove('hidden');
  toastEl.style.background = isError ? '#7d1f1f' : '#0f2538';
  setTimeout(() => toastEl.classList.add('hidden'), 2800);
}

function getCookie(name) {
  const prefix = `${name}=`;
  const parts = document.cookie ? document.cookie.split(';') : [];
  for (const part of parts) {
    const item = part.trim();
    if (item.startsWith(prefix)) return decodeURIComponent(item.slice(prefix.length));
  }
  return '';
}

function isWriteMethod(method) {
  return method === 'POST' || method === 'PATCH' || method === 'PUT' || method === 'DELETE';
}

async function api(path, options = {}) {
  const method = String(options.method || 'GET').toUpperCase();
  const isFormData = options.body instanceof FormData;
  const headers = isFormData
    ? { ...(options.headers || {}) }
    : { 'content-type': 'application/json', ...(options.headers || {}) };
  if (isWriteMethod(method)) {
    const csrfToken = getCookie('itam_csrf');
    if (csrfToken && !headers['X-CSRF-Token'] && !headers['x-csrf-token']) {
      headers['X-CSRF-Token'] = csrfToken;
    }
  }
  const response = await fetch(path, {
    headers,
    ...options,
  });

  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = body.detail || JSON.stringify(body);
    } catch (err) {
      // ignore json parse errors
    }
    throw new Error(detail);
  }

  if (response.status === 204) {
    return null;
  }
  return response.json();
}

function toNullable(value) {
  return value === '' ? null : value;
}

function toNullableNumber(value) {
  if (value === '' || value === null) return null;
  return Number(value);
}

function renderStats(summary) {
  const entries = [
    ['🧮 전체 자산', summary.total_assets],
    ['👤 할당됨', summary.assigned_assets],
    ['📦 재고', summary.in_stock_assets],
    ['🛠️ 유지보수', summary.maintenance_assets],
    ['🧹 퇴역', summary.retired_assets],
    ['⏰ 30일 내 만료 라이선스', summary.expiring_licenses_30d],
  ];

  statsEl.innerHTML = entries
    .map(([label, value]) => `<div class="stat"><span>${label}</span><strong>${value}</strong></div>`)
    .join('');
}

function optionMarkup(items, labelKey = 'name') {
  return items.map((item) => `<option value="${item.id}">${item[labelKey]}</option>`).join('');
}

function fillReferenceSelects() {
  categorySelectEl.innerHTML = '<option value="">카테고리</option>' + optionMarkup(cache.categories);
  vendorSelectEl.innerHTML = '<option value="">벤더</option>' + optionMarkup(cache.vendors);
  locationSelectEl.innerHTML = '<option value="">위치</option>' + optionMarkup(cache.locations);
}

function refName(items, id) {
  if (!id) return '-';
  const found = items.find((item) => item.id === id);
  return found ? found.name : `#${id}`;
}

function renderAssets(assets) {
  assetTableBodyEl.innerHTML = assets
    .map((asset) => {
      const assignButton = `<button class="ghost" data-action="assign" data-id="${asset.id}">👤 할당</button>`;
      const checkinButton = `<button class="danger" data-action="checkin" data-id="${asset.id}">↩️ 반납</button>`;
      const actions = asset.status === 'assigned' ? checkinButton : assignButton;
      return `
        <tr>
          <td>${asset.id}</td>
          <td><code>${asset.asset_tag}</code></td>
          <td>${asset.name}</td>
          <td>${assetTypeIconMap[asset.asset_type] || '📦'} ${assetTypeLabelMap[asset.asset_type] || asset.asset_type || '-'}</td>
          <td>${statusLabelMap[asset.status] || asset.status}</td>
          <td>${asset.license_plan || '-'}</td>
          <td>${asset.contract_end_date || '-'}</td>
          <td>${refName(cache.categories, asset.category_id)}</td>
          <td>${refName(cache.vendors, asset.vendor_id)}</td>
          <td>${refName(cache.locations, asset.location_id)}</td>
          <td><div class="asset-actions">${actions}</div></td>
        </tr>
      `;
    })
    .join('');
}

function renderLicenses(licenses) {
  licenseListEl.innerHTML = licenses
    .map(
      (license) =>
        `<li><strong>${license.software_name}</strong> - ${license.seats_used}/${license.seats_total}석, 갱신일: ${license.renewal_date || '-'}, 상태: ${licenseStatusLabelMap[license.status] || license.status}</li>`
    )
    .join('');
}

async function refreshSummary() {
  const summary = await api('/api/v1/dashboard/summary');
  renderStats(summary);
}

async function refreshReferences() {
  const [categories, vendors, locations] = await Promise.all([
    api('/api/v1/categories'),
    api('/api/v1/vendors'),
    api('/api/v1/locations'),
  ]);
  cache = { categories, vendors, locations };
  fillReferenceSelects();
}

async function refreshAssets() {
  const queryString = getAssetQueryString();
  const assets = await api(`/api/v1/assets${queryString ? `?${queryString}` : ''}`);
  renderAssets(assets);
}

function getAssetQueryString() {
  const params = new URLSearchParams();
  const q = assetSearchInputEl.value.trim();
  if (q) params.set('q', q);
  if (assetTypeFilterEl.value) params.set('asset_type', assetTypeFilterEl.value);
  if (assetStatusFilterEl.value) params.set('status', assetStatusFilterEl.value);
  params.set('sort_by', assetSortBySelectEl.value || 'id');
  params.set('sort_order', assetSortOrderSelectEl.value || 'desc');
  return params.toString();
}

async function refreshLicenses() {
  const licenses = await api('/api/v1/licenses');
  renderLicenses(licenses);
}

function bindForm(formId, endpoint, builder, afterSuccess) {
  const form = document.getElementById(formId);
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      const payload = builder(new FormData(form));
      await api(endpoint, { method: 'POST', body: JSON.stringify(payload) });
      form.reset();
      showToast('저장되었습니다');
      await afterSuccess();
    } catch (error) {
      showToast(error.message, true);
    }
  });
}

function bindAssetActions() {
  assetTableBodyEl.addEventListener('click', async (event) => {
    const target = event.target;
    if (!(target instanceof HTMLButtonElement)) return;

    const action = target.dataset.action;
    const id = target.dataset.id;
    if (!action || !id) return;

    try {
      if (action === 'assign') {
        const assigneeName = window.prompt('할당받는 사람 이름을 입력하세요.');
        if (!assigneeName) return;
        const assigneeEmail = window.prompt('이메일 (선택)') || null;
        const department = window.prompt('부서명 (선택)') || null;
        await api(`/api/v1/assets/${id}/assign`, {
          method: 'POST',
          body: JSON.stringify({ assignee_name: assigneeName, assignee_email: assigneeEmail, department }),
        });
        showToast('자산이 할당되었습니다');
      }

      if (action === 'checkin') {
        await api(`/api/v1/assets/${id}/checkin`, { method: 'POST' });
        showToast('자산이 반납되었습니다');
      }

      await Promise.all([refreshAssets(), refreshSummary()]);
    } catch (error) {
      showToast(error.message, true);
    }
  });
}

function bindExcelImport() {
  excelImportFormEl.addEventListener('submit', async (event) => {
    event.preventDefault();
    const file = excelFileInputEl.files?.[0];
    if (!file) {
      showToast('업로드할 파일을 선택하세요.', true);
      return;
    }

    const formData = new FormData();
    formData.append('file', file);

    try {
      const result = await api('/api/v1/assets/import-excel', {
        method: 'POST',
        body: formData,
      });
      showToast(`업로드 완료: ${result.imported_count}건 등록, ${result.skipped_count}건 건너뜀`);
      excelImportFormEl.reset();
      await Promise.all([refreshReferences(), refreshAssets(), refreshSummary()]);
      if (result.errors && result.errors.length > 0) {
        console.warn('엑셀 업로드 경고:', result.errors);
      }
    } catch (error) {
      showToast(error.message, true);
    }
  });
}

bindForm(
  'categoryForm',
  '/api/v1/categories',
  (formData) => ({ name: formData.get('name'), description: null }),
  async () => {
    await refreshReferences();
  }
);

bindForm(
  'vendorForm',
  '/api/v1/vendors',
  (formData) => ({ name: formData.get('name'), support_email: null, support_phone: null }),
  async () => {
    await refreshReferences();
  }
);

bindForm(
  'locationForm',
  '/api/v1/locations',
  (formData) => ({ name: formData.get('name'), address: null }),
  async () => {
    await refreshReferences();
  }
);

bindForm(
  'assetForm',
  '/api/v1/assets',
  (formData) => ({
    asset_tag: formData.get('asset_tag'),
    name: formData.get('name'),
    asset_type: formData.get('asset_type'),
    serial_number: toNullable(formData.get('serial_number')),
    model_number: toNullable(formData.get('model_number')),
    license_plan: toNullable(formData.get('license_plan')),
    purchase_date: toNullable(formData.get('purchase_date')),
    purchase_cost: toNullableNumber(formData.get('purchase_cost')),
    warranty_expiry: toNullable(formData.get('warranty_expiry')),
    contract_start_date: toNullable(formData.get('contract_start_date')),
    contract_end_date: toNullable(formData.get('contract_end_date')),
    renewal_cycle: toNullable(formData.get('renewal_cycle')),
    status: formData.get('status'),
    notes: toNullable(formData.get('notes')),
    category_id: toNullableNumber(formData.get('category_id')),
    vendor_id: toNullableNumber(formData.get('vendor_id')),
    location_id: toNullableNumber(formData.get('location_id')),
  }),
  async () => {
    await Promise.all([refreshAssets(), refreshSummary()]);
  }
);

bindForm(
  'licenseForm',
  '/api/v1/licenses',
  (formData) => ({
    software_name: formData.get('software_name'),
    license_key: formData.get('license_key'),
    seats_total: Number(formData.get('seats_total')),
    seats_used: Number(formData.get('seats_used') || 0),
    renewal_date: toNullable(formData.get('renewal_date')),
    status: formData.get('status'),
  }),
  async () => {
    await Promise.all([refreshLicenses(), refreshSummary()]);
  }
);

document.getElementById('refreshSummaryBtn').addEventListener('click', () => refreshSummary().catch((e) => showToast(e.message, true)));
document.getElementById('refreshAssetsBtn').addEventListener('click', () => refreshAssets().catch((e) => showToast(e.message, true)));
document.getElementById('refreshLicensesBtn').addEventListener('click', () => refreshLicenses().catch((e) => showToast(e.message, true)));
assetExportBtnEl.addEventListener('click', (event) => {
  event.preventDefault();
  const queryString = getAssetQueryString();
  window.location.href = `/api/v1/assets/export-excel${queryString ? `?${queryString}` : ''}`;
});
assetSearchInputEl.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') {
    event.preventDefault();
    refreshAssets().catch((e) => showToast(e.message, true));
  }
});
assetTypeFilterEl.addEventListener('change', () => refreshAssets().catch((e) => showToast(e.message, true)));
assetStatusFilterEl.addEventListener('change', () => refreshAssets().catch((e) => showToast(e.message, true)));
assetSortBySelectEl.addEventListener('change', () => refreshAssets().catch((e) => showToast(e.message, true)));
assetSortOrderSelectEl.addEventListener('change', () => refreshAssets().catch((e) => showToast(e.message, true)));

bindAssetActions();
bindExcelImport();

(async () => {
  try {
    await Promise.all([refreshReferences(), refreshSummary(), refreshAssets(), refreshLicenses()]);
  } catch (error) {
    showToast(error.message, true);
  }
})();
