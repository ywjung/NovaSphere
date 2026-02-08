const toastEl = document.getElementById('toast');

const statusLabelMap = {
  재고: '재고',
  할당됨: '할당됨',
  유지보수: '유지보수',
  퇴역: '퇴역',
  폐기: '폐기',
  in_stock: '재고',
  assigned: '할당됨',
  maintenance: '유지보수',
  retired: '퇴역',
  disposed: '폐기',
};

const assetTypeLabelMap = {
  하드웨어: '하드웨어',
  소프트웨어: '소프트웨어',
  서브스크립션: '서브스크립션',
  기타: '기타',
  hardware: '하드웨어',
  software: '소프트웨어',
  subscription: '서브스크립션',
  other: '기타',
};

const licenseStatusLabelMap = {
  사용중: '사용중',
  만료: '만료',
  active: '사용중',
  expired: '만료',
};

function showToast(message, isError = false) {
  if (!toastEl) return;
  toastEl.textContent = message;
  toastEl.classList.remove('hidden');
  toastEl.style.background = isError ? '#7d1f1f' : '#122b46';
  setTimeout(() => toastEl.classList.add('hidden'), 2800);
}

async function api(path, options = {}) {
  const isFormData = options.body instanceof FormData;
  const headers = isFormData ? { ...(options.headers || {}) } : { 'content-type': 'application/json', ...(options.headers || {}) };
  const response = await fetch(path, { headers, ...options });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = body.detail || JSON.stringify(body);
    } catch (_) {}
    throw new Error(detail);
  }
  if (response.status === 204) return null;
  return response.json();
}

function toNullable(value) {
  return value === '' ? null : value;
}

function toNullableNumber(value) {
  if (value === '' || value === null) return null;
  return Number(value);
}

function formatNumberKR(value) {
  if (value === null || value === undefined || value === '') return '-';
  const num = Number(value);
  if (Number.isNaN(num)) return String(value);
  return num.toLocaleString('ko-KR');
}

function formatDateKR(value) {
  if (!value) return '-';
  const dt = new Date(`${value}T00:00:00`);
  if (Number.isNaN(dt.getTime())) return String(value);
  return dt.toLocaleDateString('ko-KR');
}

function formatDateTimeKR(value) {
  if (!value) return '-';
  const dt = new Date(value);
  if (Number.isNaN(dt.getTime())) return String(value);
  return dt.toLocaleString('ko-KR', { hour12: false });
}

function setActiveMenu() {
  const page = document.body.dataset.page;
  document.querySelectorAll('[data-nav]').forEach((link) => {
    if (link.dataset.nav === page) link.classList.add('active');
  });
}

function optionMarkup(items) {
  return items.map((item) => `<option value="${item.id}">${item.name}</option>`).join('');
}

async function loadReferenceOptions({ categorySelect, vendorSelect, locationSelect, stockTypeSelect, assetTypeSelect, assetStatusSelect, renewalCycleSelect, licenseStatusSelect }) {
  const [categories, vendors, locations, stockTypes, assetTypes, assetStatuses, renewalCycles, licenseStatuses] = await Promise.all([
    api('/api/v1/categories'),
    api('/api/v1/vendors'),
    api('/api/v1/locations'),
    api('/api/v1/stock-types'),
    api('/api/v1/asset-types'),
    api('/api/v1/asset-statuses'),
    api('/api/v1/renewal-cycles'),
    api('/api/v1/license-statuses'),
  ]);

  if (categorySelect) categorySelect.innerHTML = '<option value="">카테고리</option>' + optionMarkup(categories);
  if (vendorSelect) vendorSelect.innerHTML = '<option value="">벤더</option>' + optionMarkup(vendors);
  if (locationSelect) locationSelect.innerHTML = '<option value="">위치</option>' + optionMarkup(locations);
  if (stockTypeSelect) stockTypeSelect.innerHTML = '<option value="">재고 형태</option>' + optionMarkup(stockTypes);
  if (assetTypeSelect) assetTypeSelect.innerHTML = '<option value="">자산 유형</option>' + optionMarkup(assetTypes);
  if (assetStatusSelect) assetStatusSelect.innerHTML = '<option value="">자산 상태</option>' + assetStatuses.map((item) => `<option value="${item.name}">${item.description || item.name}</option>`).join('');
  if (renewalCycleSelect) renewalCycleSelect.innerHTML = '<option value="">갱신주기</option>' + optionMarkup(renewalCycles);
  if (licenseStatusSelect) licenseStatusSelect.innerHTML = '<option value="">라이선스 상태</option>' + licenseStatuses.map((item) => `<option value="${item.name}">${item.description || item.name}</option>`).join('');

  return { categories, vendors, locations, stockTypes, assetTypes, assetStatuses, renewalCycles, licenseStatuses };
}

function bindSimpleForm(formId, endpoint, builder, onSuccess) {
  const form = document.getElementById(formId);
  if (!form) return;
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      const payload = builder(new FormData(form));
      await api(endpoint, { method: 'POST', body: JSON.stringify(payload) });
      form.reset();
      showToast('저장되었습니다');
      if (onSuccess) await onSuccess();
    } catch (error) {
      showToast(error.message, true);
    }
  });
}

function initDashboard() {
  const statsEl = document.getElementById('stats');
  const statusDistListEl = document.getElementById('statusDistList');
  const assetTypeDistListEl = document.getElementById('assetTypeDistList');
  const topCategoryListEl = document.getElementById('topCategoryList');
  const topLocationListEl = document.getElementById('topLocationList');
  const monthlyTrendListEl = document.getElementById('monthlyTrendList');
  const dueSoonBody = document.getElementById('dueSoonBody');
  const recentBody = document.getElementById('recentAssetBody');
  const refreshBtn = document.getElementById('refreshDashboardBtn');

  if (!statsEl) return;
  const dueTypeLabelMap = {
    warranty: '보증',
    contract: '계약',
    license: '라이선스',
  };

  const renderStats = (summary) => {
    const entries = [
      ['전체 자산', summary.total_assets],
      ['할당됨', summary.assigned_assets],
      ['재고', summary.in_stock_assets],
      ['유지보수', summary.maintenance_assets],
      ['퇴역', summary.retired_assets],
      ['30일 내 만료 라이선스', summary.expiring_licenses_30d],
    ];
    statsEl.innerHTML = entries.map(([k, v]) => `<div class="stat"><span>${k}</span><strong>${v}</strong></div>`).join('');
  };

  const renderMetricList = (el, items, emptyText = '데이터 없음') => {
    if (!el) return;
    if (!items?.length) {
      el.innerHTML = `<li class="page-sub">${emptyText}</li>`;
      return;
    }
    const max = Math.max(...items.map((item) => item.count), 1);
    el.innerHTML = items
      .map(
        (item) => `
          <li class="metric-item">
            <div class="metric-head">
              <span class="metric-label">${item.label}</span>
              <span class="metric-value">${item.count}</span>
            </div>
            <div class="metric-track"><div class="metric-bar" style="width:${Math.max(6, Math.round((item.count / max) * 100))}%"></div></div>
          </li>
        `
      )
      .join('');
  };

  const renderMonthlyTrend = (points) => {
    if (!monthlyTrendListEl) return;
    if (!points?.length) {
      monthlyTrendListEl.innerHTML = '<div class="page-sub">데이터 없음</div>';
      return;
    }
    const max = Math.max(...points.map((p) => p.count), 1);
    monthlyTrendListEl.innerHTML = points
      .map(
        (p) => `
          <div class="trend-row">
            <code>${p.month}</code>
            <div class="trend-bar-wrap"><div class="trend-bar" style="width:${Math.max(6, Math.round((p.count / max) * 100))}%"></div></div>
            <span class="trend-val">${p.count}</span>
          </div>
        `
      )
      .join('');
  };

  const renderDueSoon = (items) => {
    if (!dueSoonBody) return;
    if (!items?.length) {
      dueSoonBody.innerHTML = '<tr><td colspan="4" class="page-sub">임박 일정이 없습니다.</td></tr>';
      return;
    }
    dueSoonBody.innerHTML = items
      .map(
        (item) => `
          <tr>
            <td>${dueTypeLabelMap[item.due_type] || item.due_type}</td>
            <td>${item.name}</td>
            <td>${item.due_date}</td>
            <td>${item.days_left >= 0 ? `D-${item.days_left}` : `D+${Math.abs(item.days_left)}`}</td>
          </tr>
        `
      )
      .join('');
  };

  const renderRecent = (assets) => {
    if (!recentBody) return;
    recentBody.innerHTML = assets
      .slice(0, 8)
      .map((a) => `<tr><td><code>${a.asset_tag}</code></td><td>${a.name}</td><td>${assetTypeLabelMap[a.asset_type] || a.asset_type}</td><td>${statusLabelMap[a.status] || a.status}</td></tr>`)
      .join('');
  };

  const refresh = async () => {
    try {
      const [monitor, assets] = await Promise.all([api('/api/v1/dashboard/monitor'), api('/api/v1/assets?sort_by=created_at&sort_order=desc')]);
      renderStats(monitor.summary);
      renderMetricList(statusDistListEl, monitor.status_distribution);
      renderMetricList(assetTypeDistListEl, monitor.asset_type_distribution);
      renderMetricList(topCategoryListEl, monitor.top_categories, '카테고리 데이터 없음');
      renderMetricList(topLocationListEl, monitor.top_locations, '위치 데이터 없음');
      renderMonthlyTrend(monitor.monthly_registrations);
      renderDueSoon(monitor.due_soon);
      renderRecent(assets);
    } catch (e) {
      showToast(e.message, true);
    }
  };

  refreshBtn?.addEventListener('click', refresh);
  refresh();
}

function initReferencePage() {
  const categoryList = document.getElementById('refCategoryList');
  const vendorList = document.getElementById('refVendorList');
  const locationList = document.getElementById('refLocationList');
  const stockTypeList = document.getElementById('refStockTypeList');
  const assetTypeList = document.getElementById('refAssetTypeList');
  const assetStatusList = document.getElementById('refAssetStatusList');
  const licenseStatusList = document.getElementById('refLicenseStatusList');
  const renewalCycleList = document.getElementById('refRenewalCycleList');
  const tabMenu = document.getElementById('referenceTabMenu');
  const editModal = document.getElementById('refEditModal');
  const editForm = document.getElementById('refEditForm');
  const editNameInput = document.getElementById('refEditName');
  const editCancelBtn = document.getElementById('refEditCancelBtn');
  const editState = { type: null, id: null };

  const renderReferenceList = (el, items, type) => {
    if (!el) return;
    el.innerHTML = items
      .map(
        (item) => `
        <li class="ref-item" data-ref-type="${type}" data-ref-id="${item.id}">
          <div class="ref-row">
            <div class="ref-main">
              <span class="drag-handle" title="드래그하여 순서 변경" aria-label="순서 이동 핸들">
                <span class="dot-grid" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
              </span>
              <span class="ref-name">${item.name}</span>
              <span class="usage-badge">사용 ${item.usage_count ?? 0}</span>
            </div>
            <div class="ref-actions">
              <button class="ghost" title="이름 수정" data-ref-type="${type}" data-ref-id="${item.id}" data-action="edit">✏️</button>
              <button class="ghost" title="위로" data-ref-type="${type}" data-ref-id="${item.id}" data-direction="up">⤴</button>
              <button class="ghost" title="아래로" data-ref-type="${type}" data-ref-id="${item.id}" data-direction="down">⤵</button>
              <button class="${(item.usage_count ?? 0) === 0 ? 'danger' : 'ghost'}" ${
          (item.usage_count ?? 0) === 0 ? '' : 'disabled'
        } title="${(item.usage_count ?? 0) === 0 ? '삭제' : '사용중이라 삭제 불가'}" data-ref-type="${type}" data-ref-id="${item.id}" data-action="delete">🗑</button>
            </div>
          </div>
        </li>
      `
      )
      .join('');
  };

  const persistOrder = async (listEl, type) => {
    const ids = Array.from(listEl.querySelectorAll('.ref-item')).map((el) => Number(el.dataset.refId));
    await api(`/api/v1/${type}/reorder`, { method: 'POST', body: JSON.stringify({ ids }) });
  };

  const bindDragSort = (listEl, type) => {
    if (!listEl) return;
    let draggingEl = null;
    let dirtyOrder = false;
    let markerEl = null;
    let moveHandler = null;
    let upHandler = null;

    const clearDropMarks = () => {
      listEl.querySelectorAll('.ref-item.drop-before, .ref-item.drop-after').forEach((item) => {
        item.classList.remove('drop-before', 'drop-after');
      });
      markerEl = null;
    };

    const onPointerDown = (event) => {
      const target = event.target;
      if (!(target instanceof Element)) return;
      const handle = target.closest('.drag-handle');
      if (!handle) return;
      const item = handle.closest('.ref-item');
      if (!item) return;
      event.preventDefault();
      draggingEl = item;
      dirtyOrder = false;
      clearDropMarks();
      item.classList.add('dragging');
      moveHandler = (moveEvent) => {
        if (!draggingEl) return;
        const overEl = document.elementFromPoint(moveEvent.clientX, moveEvent.clientY);
        if (!(overEl instanceof Element)) return;
        const overItem = overEl.closest('.ref-item');
        if (!overItem || overItem === draggingEl || !listEl.contains(overItem)) return;
        const rect = overItem.getBoundingClientRect();
        const before = moveEvent.clientY < rect.top + rect.height / 2;
        clearDropMarks();
        overItem.classList.add(before ? 'drop-before' : 'drop-after');
        markerEl = overItem;
        const next = before ? overItem : overItem.nextSibling;
        if (next !== draggingEl) {
          listEl.insertBefore(draggingEl, next);
          dirtyOrder = true;
        }
      };
      upHandler = async () => {
        document.removeEventListener('mousemove', moveHandler);
        document.removeEventListener('mouseup', upHandler);
        clearDropMarks();
        if (draggingEl) draggingEl.classList.remove('dragging');
        draggingEl = null;
        if (!dirtyOrder) return;
        try {
          await persistOrder(listEl, type);
          showToast('순서가 저장되었습니다');
        } catch (e) {
          showToast(e.message, true);
          await refreshRefs();
        } finally {
          dirtyOrder = false;
        }
      };
      document.addEventListener('mousemove', moveHandler);
      document.addEventListener('mouseup', upHandler);
    };

    listEl.addEventListener('mousedown', onPointerDown);
  };

  const refreshRefs = async () => {
    try {
      const [categories, vendors, locations, stockTypes, assetTypes, assetStatuses, licenseStatuses, renewalCycles] = await Promise.all([
        api('/api/v1/categories'),
        api('/api/v1/vendors'),
        api('/api/v1/locations'),
        api('/api/v1/stock-types'),
        api('/api/v1/asset-types'),
        api('/api/v1/asset-statuses'),
        api('/api/v1/license-statuses'),
        api('/api/v1/renewal-cycles'),
      ]);
      renderReferenceList(categoryList, categories, 'categories');
      renderReferenceList(vendorList, vendors, 'vendors');
      renderReferenceList(locationList, locations, 'locations');
      renderReferenceList(stockTypeList, stockTypes, 'stock-types');
      renderReferenceList(assetTypeList, assetTypes, 'asset-types');
      renderReferenceList(assetStatusList, assetStatuses, 'asset-statuses');
      renderReferenceList(licenseStatusList, licenseStatuses, 'license-statuses');
      renderReferenceList(renewalCycleList, renewalCycles, 'renewal-cycles');
    } catch (e) {
      showToast(e.message, true);
    }
  };

  bindSimpleForm('categoryForm', '/api/v1/categories', (fd) => ({ name: fd.get('name'), description: null }), refreshRefs);
  bindSimpleForm('vendorForm', '/api/v1/vendors', (fd) => ({ name: fd.get('name'), support_email: null, support_phone: null }), refreshRefs);
  bindSimpleForm('locationForm', '/api/v1/locations', (fd) => ({ name: fd.get('name'), address: null }), refreshRefs);
  bindSimpleForm('stockTypeForm', '/api/v1/stock-types', (fd) => ({ name: fd.get('name'), description: null }), refreshRefs);
  bindSimpleForm('assetTypeForm', '/api/v1/asset-types', (fd) => ({ name: fd.get('name'), description: null }), refreshRefs);
  bindSimpleForm('assetStatusForm', '/api/v1/asset-statuses', (fd) => ({ name: fd.get('name'), description: null }), refreshRefs);
  bindSimpleForm('licenseStatusForm', '/api/v1/license-statuses', (fd) => ({ name: fd.get('name'), description: null }), refreshRefs);
  bindSimpleForm('renewalCycleForm', '/api/v1/renewal-cycles', (fd) => ({ name: fd.get('name'), description: null }), refreshRefs);

  const onMove = async (event) => {
    const target = event.target;
    if (!(target instanceof HTMLButtonElement)) return;
    if (target.disabled) return;
    const type = target.dataset.refType;
    const id = target.dataset.refId;
    const action = target.dataset.action;
    const direction = target.dataset.direction;
    if (!type || !id) return;
    try {
      if (action === 'edit') {
        const currentName = target.closest('.ref-item')?.querySelector('.ref-name')?.textContent?.trim() || '';
        editState.type = type;
        editState.id = id;
        if (editNameInput) editNameInput.value = currentName;
        editModal?.classList.remove('hidden');
        editNameInput?.focus();
        editNameInput?.select();
        return;
      } else if (action === 'delete') {
        await api(`/api/v1/${type}/${id}`, { method: 'DELETE' });
      } else if (direction) {
        await api(`/api/v1/${type}/${id}/move?direction=${direction}`, { method: 'POST' });
      }
      await refreshRefs();
    } catch (e) {
      showToast(e.message, true);
    }
  };

  categoryList?.addEventListener('click', onMove);
  vendorList?.addEventListener('click', onMove);
  locationList?.addEventListener('click', onMove);
  stockTypeList?.addEventListener('click', onMove);
  assetTypeList?.addEventListener('click', onMove);
  assetStatusList?.addEventListener('click', onMove);
  licenseStatusList?.addEventListener('click', onMove);
  renewalCycleList?.addEventListener('click', onMove);

  const closeEditModal = () => {
    editModal?.classList.add('hidden');
    editState.type = null;
    editState.id = null;
    if (editForm) editForm.reset();
  };

  editModal?.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.close === '1') closeEditModal();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && editModal && !editModal.classList.contains('hidden')) closeEditModal();
  });
  editCancelBtn?.addEventListener('click', closeEditModal);
  editForm?.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!editState.type || !editState.id || !editNameInput) return;
    const nextName = editNameInput.value.trim();
    if (!nextName) return showToast('이름을 입력하세요.', true);
    try {
      await api(`/api/v1/${editState.type}/${editState.id}`, { method: 'PATCH', body: JSON.stringify({ name: nextName }) });
      closeEditModal();
      await refreshRefs();
      showToast('수정되었습니다');
    } catch (e) {
      showToast(e.message, true);
    }
  });
  bindDragSort(categoryList, 'categories');
  bindDragSort(vendorList, 'vendors');
  bindDragSort(locationList, 'locations');
  bindDragSort(stockTypeList, 'stock-types');
  bindDragSort(assetTypeList, 'asset-types');
  bindDragSort(assetStatusList, 'asset-statuses');
  bindDragSort(licenseStatusList, 'license-statuses');
  bindDragSort(renewalCycleList, 'renewal-cycles');

  tabMenu?.addEventListener('click', (event) => {
    const target = event.target;
    if (!(target instanceof HTMLButtonElement)) return;
    const tab = target.dataset.tab;
    if (!tab) return;

    tabMenu.querySelectorAll('.tab-btn').forEach((btn) => btn.classList.remove('active'));
    target.classList.add('active');

    document.querySelectorAll('.tab-panel').forEach((panel) => panel.classList.remove('active'));
    const selected = document.querySelector(`.tab-panel[data-panel="${tab}"]`);
    if (selected) selected.classList.add('active');
  });

  refreshRefs();
}

function initAssetCreatePage() {
  const form = document.getElementById('assetForm');
  if (!form) return;

  loadReferenceOptions({
    categorySelect: document.getElementById('categorySelect'),
    vendorSelect: document.getElementById('vendorSelect'),
    locationSelect: document.getElementById('locationSelect'),
    stockTypeSelect: document.getElementById('stockTypeSelect'),
    assetTypeSelect: document.getElementById('assetTypeSelect'),
    assetStatusSelect: document.getElementById('assetStatus'),
    renewalCycleSelect: document.getElementById('renewalCycleSelect'),
  }).catch((e) => showToast(e.message, true));

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      const fd = new FormData(form);
      const payload = {
        asset_tag: fd.get('asset_tag'),
        name: fd.get('name'),
        asset_type: fd.get('asset_type'),
        serial_number: toNullable(fd.get('serial_number')),
        model_number: toNullable(fd.get('model_number')),
        license_plan: toNullable(fd.get('license_plan')),
        purchase_date: toNullable(fd.get('purchase_date')),
        purchase_cost: toNullableNumber(fd.get('purchase_cost')),
        warranty_expiry: toNullable(fd.get('warranty_expiry')),
        contract_start_date: toNullable(fd.get('contract_start_date')),
        contract_end_date: toNullable(fd.get('contract_end_date')),
        renewal_cycle: toNullable(fd.get('renewal_cycle')),
        status: fd.get('status'),
        notes: toNullable(fd.get('notes')),
        category_id: toNullableNumber(fd.get('category_id')),
        vendor_id: toNullableNumber(fd.get('vendor_id')),
        location_id: toNullableNumber(fd.get('location_id')),
        stock_type_id: toNullableNumber(fd.get('stock_type_id')),
      };
      await api('/api/v1/assets', { method: 'POST', body: JSON.stringify(payload) });
      showToast('자산이 등록되었습니다');
      form.reset();
    } catch (e) {
      showToast(e.message, true);
    }
  });
}

function initAssetListPage() {
  const bodyEl = document.getElementById('assetTableBody');
  const exportBtn = document.getElementById('assetExportBtn');
  const searchInput = document.getElementById('assetSearchInput');
  const typeFilter = document.getElementById('assetTypeFilter');
  const statusFilter = document.getElementById('assetStatusFilter');
  const categoryFilter = document.getElementById('assetCategoryFilter');
  const vendorFilter = document.getElementById('assetVendorFilter');
  const locationFilter = document.getElementById('assetLocationFilter');
  const stockTypeFilter = document.getElementById('assetStockTypeFilter');
  const sortBy = document.getElementById('assetSortBySelect');
  const sortOrder = document.getElementById('assetSortOrderSelect');
  const memoModal = document.getElementById('assetMemoModal');
  const memoForm = document.getElementById('assetMemoForm');
  const memoInput = document.getElementById('assetMemoInput');
  const memoCancelBtn = document.getElementById('assetMemoCancelBtn');
  const detailModal = document.getElementById('assetDetailModal');
  const detailBody = document.getElementById('assetDetailBody');
  const detailCloseBtn = document.getElementById('assetDetailCloseBtn');
  const detailPrintBtn = document.getElementById('assetDetailPrintBtn');
  const editModal = document.getElementById('assetEditModal');
  const editForm = document.getElementById('assetEditForm');
  const editCancelBtn = document.getElementById('assetEditCancelBtn');
  const historyModal = document.getElementById('assetHistoryModal');
  const historyBody = document.getElementById('assetHistoryBody');
  const historyCloseBtn = document.getElementById('assetHistoryCloseBtn');

  if (!bodyEl) return;

  let refs = { categories: [], vendors: [], locations: [], stockTypes: [], assetTypes: [], assetStatuses: [], renewalCycles: [] };
  const memoState = { assetId: null };
  const detailState = { asset: null };
  const editState = { assetId: null };

  const refName = (items, id) => {
    if (!id) return '-';
    const found = items.find((i) => i.id === id);
    return found ? found.name : `#${id}`;
  };

  const queryString = () => {
    const p = new URLSearchParams();
    if (searchInput.value.trim()) p.set('q', searchInput.value.trim());
    if (typeFilter.value) p.set('asset_type', typeFilter.value);
    if (statusFilter.value) p.set('status', statusFilter.value);
    if (categoryFilter?.value) p.set('category_id', categoryFilter.value);
    if (vendorFilter?.value) p.set('vendor_id', vendorFilter.value);
    if (locationFilter?.value) p.set('location_id', locationFilter.value);
    if (stockTypeFilter?.value) p.set('stock_type_id', stockTypeFilter.value);
    p.set('sort_by', sortBy.value || 'id');
    p.set('sort_order', sortOrder.value || 'desc');
    return p.toString();
  };

  const setSelectOptions = (el, items, allLabel, labeler = (item) => item.name) => {
    if (!el) return;
    const prev = el.value;
    el.innerHTML = `<option value="">${allLabel}</option>` + items.map((item) => `<option value="${item.id}">${labeler(item)}</option>`).join('');
    if (prev && items.some((item) => String(item.id) === prev)) el.value = prev;
  };

  const setCodeOptions = (el, items, allLabel, labeler) => {
    if (!el) return;
    const prev = el.value;
    el.innerHTML = `<option value="">${allLabel}</option>` + items.map((item) => `<option value="${item.name}">${labeler(item)}</option>`).join('');
    if (prev && items.some((item) => item.name === prev)) el.value = prev;
  };

  const render = (assets) => {
    bodyEl.innerHTML = assets
      .map((a) => {
        const encodedNotes = encodeURIComponent(a.notes || '');
        const memoBtn = `<button class="ghost memo-btn ${a.notes ? 'has-note' : ''}" data-action="memo" data-id="${a.id}" data-notes="${encodedNotes}">📝 메모</button>`;
        const actionBtns = `
          <div class="ref-actions">
            <button class="ghost" data-action="edit" data-id="${a.id}">✏️ 수정</button>
            <button class="ghost" data-action="history" data-id="${a.id}">🕘 이력</button>
          </div>`;
        return `<tr class="asset-row-clickable" data-asset-id="${a.id}">
          <td>${a.id}</td>
          <td><code>${a.asset_tag}</code></td>
          <td>${a.name}</td>
          <td>${assetTypeLabelMap[a.asset_type] || a.asset_type}</td>
          <td>${statusLabelMap[a.status] || a.status}</td>
          <td>${a.license_plan || '-'}</td>
          <td>${formatDateKR(a.contract_end_date)}</td>
          <td>${refName(refs.categories, a.category_id)}</td>
          <td>${refName(refs.vendors, a.vendor_id)}</td>
          <td>${refName(refs.locations, a.location_id)}</td>
          <td>${memoBtn}</td>
          <td>${actionBtns}</td>
        </tr>`;
      })
      .join('');
  };

  const closeMemoModal = () => {
    memoModal?.classList.add('hidden');
    memoState.assetId = null;
    if (memoForm) memoForm.reset();
  };

  const closeDetailModal = () => {
    detailModal?.classList.add('hidden');
    if (detailBody) detailBody.innerHTML = '';
    detailState.asset = null;
  };

  const closeEditModal = () => {
    editModal?.classList.add('hidden');
    editState.assetId = null;
    editForm?.reset();
  };

  const closeHistoryModal = () => {
    historyModal?.classList.add('hidden');
    if (historyBody) historyBody.innerHTML = '';
  };

  const setRefIdSelect = (el, items, selected, allLabel = '선택') => {
    if (!el) return;
    el.innerHTML = `<option value="">${allLabel}</option>` + items.map((item) => `<option value="${item.id}">${item.name}</option>`).join('');
    if (selected !== null && selected !== undefined) el.value = String(selected);
  };

  const setRefCodeSelect = (el, items, selected, allLabel = '선택') => {
    if (!el) return;
    el.innerHTML = `<option value="">${allLabel}</option>` + items.map((item) => `<option value="${item.name}">${item.name}</option>`).join('');
    if (selected !== null && selected !== undefined) el.value = String(selected);
  };

  const fillEditForm = (asset) => {
    if (!editForm) return;
    editState.assetId = asset.id;
    editForm.elements.asset_tag.value = asset.asset_tag || '';
    editForm.elements.name.value = asset.name || '';
    editForm.elements.serial_number.value = asset.serial_number || '';
    editForm.elements.model_number.value = asset.model_number || '';
    editForm.elements.license_plan.value = asset.license_plan || '';
    editForm.elements.purchase_date.value = asset.purchase_date || '';
    editForm.elements.purchase_cost.value = asset.purchase_cost ?? '';
    editForm.elements.warranty_expiry.value = asset.warranty_expiry || '';
    editForm.elements.contract_start_date.value = asset.contract_start_date || '';
    editForm.elements.contract_end_date.value = asset.contract_end_date || '';
    editForm.elements.notes.value = asset.notes || '';
    setRefIdSelect(editForm.elements.category_id, refs.categories, asset.category_id, '카테고리');
    setRefIdSelect(editForm.elements.vendor_id, refs.vendors, asset.vendor_id, '벤더');
    setRefIdSelect(editForm.elements.location_id, refs.locations, asset.location_id, '위치');
    setRefIdSelect(editForm.elements.stock_type_id, refs.stockTypes, asset.stock_type_id, '재고 형태');
    setRefCodeSelect(editForm.elements.asset_type, refs.assetTypes, asset.asset_type, '자산 유형');
    setRefCodeSelect(editForm.elements.status, refs.assetStatuses, asset.status, '자산 상태');
    setRefCodeSelect(editForm.elements.renewal_cycle, refs.renewalCycles, asset.renewal_cycle, '갱신주기');
  };

  const renderDetail = (asset) => {
    if (!detailBody) return;
    const statusClassMap = {
      재고: 'status-in-stock',
      할당됨: 'status-assigned',
      유지보수: 'status-maintenance',
      퇴역: 'status-retired',
      폐기: 'status-disposed',
      in_stock: 'status-in-stock',
      assigned: 'status-assigned',
      maintenance: 'status-maintenance',
      retired: 'status-retired',
      disposed: 'status-disposed',
    };
    const baseRows = [
      ['ID', asset.id],
      ['자산태그', asset.asset_tag],
      ['자산명', asset.name],
      ['자산유형', assetTypeLabelMap[asset.asset_type] || asset.asset_type],
      ['상태', statusLabelMap[asset.status] || asset.status],
      ['카테고리', refName(refs.categories, asset.category_id)],
      ['벤더', refName(refs.vendors, asset.vendor_id)],
      ['위치', refName(refs.locations, asset.location_id)],
    ];
    const techRows = [
      ['시리얼번호', asset.serial_number || '-'],
      ['모델번호', asset.model_number || '-'],
      ['라이선스/플랜', asset.license_plan || '-'],
      ['갱신주기', asset.renewal_cycle || '-'],
    ];
    const lifeRows = [
      ['구매일', formatDateKR(asset.purchase_date)],
      ['구매금액', formatNumberKR(asset.purchase_cost)],
      ['보증만료일', formatDateKR(asset.warranty_expiry)],
      ['계약시작일', formatDateKR(asset.contract_start_date)],
      ['계약종료일', formatDateKR(asset.contract_end_date)],
      ['등록일시', formatDateTimeKR(asset.created_at)],
    ];
    const rowHtml = (rows) =>
      rows.map(([k, v]) => `<div class="detail-item"><div class="detail-label">${k}</div><div class="detail-value">${v}</div></div>`).join('');

    detailBody.innerHTML = `
      <section class="report-head">
        <div class="report-title-row">
          <h4 class="report-title">${asset.name}</h4>
          <span class="status-chip ${statusClassMap[asset.status] || ''}">${statusLabelMap[asset.status] || asset.status}</span>
        </div>
        <div class="report-meta">
          <article class="meta-card"><div class="meta-label">자산태그</div><div class="meta-value">${asset.asset_tag}</div></article>
          <article class="meta-card"><div class="meta-label">유형</div><div class="meta-value">${assetTypeLabelMap[asset.asset_type] || asset.asset_type}</div></article>
          <article class="meta-card"><div class="meta-label">카테고리</div><div class="meta-value">${refName(refs.categories, asset.category_id)}</div></article>
          <article class="meta-card"><div class="meta-label">위치</div><div class="meta-value">${refName(refs.locations, asset.location_id)}</div></article>
        </div>
      </section>
      <div class="report-scroll">
        <div class="report-columns">
          <div class="report-col">
            <section class="report-section">
              <h4>기본 정보</h4>
              <div class="section-body">${rowHtml(baseRows)}</div>
            </section>
            <section class="report-section">
              <h4>기술/라이선스 정보</h4>
              <div class="section-body">${rowHtml(techRows)}</div>
            </section>
          </div>
          <div class="report-col">
            <section class="report-section">
              <h4>수명주기 정보</h4>
              <div class="section-body">${rowHtml(lifeRows)}</div>
            </section>
            <section class="report-section">
              <h4>메모</h4>
              <div class="section-body"><div class="detail-value">${asset.notes || '-'}</div></div>
            </section>
          </div>
        </div>
      </div>
    `;
  };

  const openDetailModal = async (assetId) => {
    const asset = await api(`/api/v1/assets/${assetId}`);
    detailState.asset = asset;
    renderDetail(asset);
    detailModal?.classList.remove('hidden');
  };

  detailModal?.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closeDetail === '1') closeDetailModal();
  });
  detailCloseBtn?.addEventListener('click', closeDetailModal);
  detailPrintBtn?.addEventListener('click', () => {
    if (!detailState.asset) return;
    const rows = detailBody?.innerHTML || '';
    const printWin = window.open('', '_blank', 'width=900,height=700');
    if (!printWin) return;
    printWin.document.write(`
      <!doctype html>
      <html lang="ko">
      <head><meta charset="utf-8"><title>자산 상세정보</title>
      <style>
        body{font-family:Arial,sans-serif;padding:20px;color:#1a1f26}
        h1{font-size:20px;margin:0 0 14px}
        .report-head{border:1px solid #d6e2f1;border-radius:10px;padding:12px;background:#f6f9ff;margin-bottom:10px}
        .report-title-row{display:flex;justify-content:space-between;align-items:center;gap:10px}
        .report-title{margin:0;font-size:18px}
        .status-chip{display:inline-flex;border:1px solid #9dbde3;background:#e5f1ff;color:#123f6d;border-radius:999px;padding:3px 10px;font-size:12px;font-weight:700}
        .report-meta{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:8px}
        .meta-card{border:1px solid #d7e3f2;border-radius:8px;background:#fff;padding:8px}
        .meta-label{font-size:11px;color:#64758a}
        .meta-value{font-weight:700;margin-top:3px}
        .report-section{border:1px solid #d7e3f2;border-radius:10px;overflow:hidden;margin-bottom:8px}
        .report-section h4{margin:0;padding:8px 10px;background:#f4f8ff;border-bottom:1px solid #dfe8f4;font-size:13px}
        .section-body{padding:10px}
        .report-sections{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
        .detail-item{display:grid;grid-template-columns:120px 1fr;gap:10px;border-bottom:1px solid #ebeff5;padding:7px 0}
        .detail-label{color:#66798f;font-size:12px}
        .detail-value{font-weight:600}
      </style></head>
      <body><h1>자산 상세정보</h1><div>${rows}</div></body></html>
    `);
    printWin.document.close();
    printWin.focus();
    printWin.print();
  });

  const refresh = async () => {
    try {
      const [categories, vendors, locations, stockTypes, assetTypes, assetStatuses, renewalCycles, assets] = await Promise.all([
        api('/api/v1/categories'),
        api('/api/v1/vendors'),
        api('/api/v1/locations'),
        api('/api/v1/stock-types'),
        api('/api/v1/asset-types'),
        api('/api/v1/asset-statuses'),
        api('/api/v1/renewal-cycles'),
        api(`/api/v1/assets?${queryString()}`),
      ]);
      refs = { categories, vendors, locations, stockTypes, assetTypes, assetStatuses, renewalCycles };
      setSelectOptions(categoryFilter, categories, '전체 카테고리');
      setSelectOptions(vendorFilter, vendors, '전체 벤더');
      setSelectOptions(locationFilter, locations, '전체 위치');
      setSelectOptions(stockTypeFilter, stockTypes, '전체 재고형태');
      setCodeOptions(typeFilter, assetTypes, '전체 자산유형', (item) => item.description || item.name);
      setCodeOptions(statusFilter, assetStatuses, '전체 상태', (item) => item.description || statusLabelMap[item.name] || item.name);
      render(assets);
    } catch (e) {
      showToast(e.message, true);
    }
  };

  document.getElementById('refreshAssetsBtn')?.addEventListener('click', refresh);
  [typeFilter, statusFilter, categoryFilter, vendorFilter, locationFilter, stockTypeFilter, sortBy, sortOrder]
    .forEach((el) => el?.addEventListener('change', refresh));
  searchInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      refresh();
    }
  });

  exportBtn?.addEventListener('click', (e) => {
    e.preventDefault();
    window.location.href = `/api/v1/assets/export-excel?${queryString()}`;
  });

  memoModal?.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.close === '1') closeMemoModal();
  });
  editModal?.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closeEdit === '1') closeEditModal();
  });
  historyModal?.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closeHistory === '1') closeHistoryModal();
  });
  memoCancelBtn?.addEventListener('click', closeMemoModal);
  editCancelBtn?.addEventListener('click', closeEditModal);
  historyCloseBtn?.addEventListener('click', closeHistoryModal);
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && memoModal && !memoModal.classList.contains('hidden')) closeMemoModal();
    if (event.key === 'Escape' && detailModal && !detailModal.classList.contains('hidden')) closeDetailModal();
    if (event.key === 'Escape' && editModal && !editModal.classList.contains('hidden')) closeEditModal();
    if (event.key === 'Escape' && historyModal && !historyModal.classList.contains('hidden')) closeHistoryModal();
  });
  memoForm?.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!memoState.assetId || !memoInput) return;
    try {
      await api(`/api/v1/assets/${memoState.assetId}/memo`, { method: 'PATCH', body: JSON.stringify({ notes: memoInput.value }) });
      closeMemoModal();
      showToast('메모가 저장되었습니다');
      await refresh();
    } catch (err) {
      showToast(err.message, true);
    }
  });
  editForm?.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!editState.assetId) return;
    try {
      const fd = new FormData(editForm);
      const payload = {
        asset_tag: fd.get('asset_tag'),
        name: fd.get('name'),
        asset_type: toNullable(fd.get('asset_type')),
        status: toNullable(fd.get('status')),
        category_id: toNullableNumber(fd.get('category_id')),
        vendor_id: toNullableNumber(fd.get('vendor_id')),
        location_id: toNullableNumber(fd.get('location_id')),
        stock_type_id: toNullableNumber(fd.get('stock_type_id')),
        serial_number: toNullable(fd.get('serial_number')),
        model_number: toNullable(fd.get('model_number')),
        license_plan: toNullable(fd.get('license_plan')),
        renewal_cycle: toNullable(fd.get('renewal_cycle')),
        purchase_date: toNullable(fd.get('purchase_date')),
        purchase_cost: toNullableNumber(fd.get('purchase_cost')),
        warranty_expiry: toNullable(fd.get('warranty_expiry')),
        contract_start_date: toNullable(fd.get('contract_start_date')),
        contract_end_date: toNullable(fd.get('contract_end_date')),
        notes: toNullable(fd.get('notes')),
      };
      await api(`/api/v1/assets/${editState.assetId}`, { method: 'PATCH', body: JSON.stringify(payload) });
      closeEditModal();
      showToast('자산 정보가 수정되었습니다');
      await refresh();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  bodyEl.addEventListener('click', async (e) => {
    const target = e.target;
    if (!(target instanceof Element)) return;
    const button = target.closest('button');
    if (button instanceof HTMLButtonElement) {
      const id = button.dataset.id;
      const action = button.dataset.action;
      if (!id || !action) return;
      try {
        if (action === 'memo') {
          memoState.assetId = id;
          if (memoInput) memoInput.value = decodeURIComponent(button.dataset.notes || '');
          memoModal?.classList.remove('hidden');
          memoInput?.focus();
        } else if (action === 'edit') {
          const asset = await api(`/api/v1/assets/${id}`);
          fillEditForm(asset);
          editModal?.classList.remove('hidden');
        } else if (action === 'history') {
          const history = await api(`/api/v1/assets/${id}/history`);
          if (!historyBody) return;
          historyBody.innerHTML = history
            .map((row) => {
              const details = Object.values(row.changes || {})
                .map((change) => `${change.label}: ${change.from ?? '-'} → ${change.to ?? '-'}`)
                .join('<br/>');
              return `<tr>
                <td>${formatDateTimeKR(row.changed_at)}</td>
                <td>${row.changed_summary || '-'}</td>
                <td>${details || '-'}</td>
              </tr>`;
            })
            .join('');
          if (!history.length) {
            historyBody.innerHTML = '<tr><td colspan="3" class="page-sub">변경 이력이 없습니다.</td></tr>';
          }
          historyModal?.classList.remove('hidden');
        }
      } catch (err) {
        showToast(err.message, true);
      }
      return;
    }
    const row = target.closest('tr[data-asset-id]');
    if (!row) return;
    const assetId = row.getAttribute('data-asset-id');
    if (!assetId) return;
    try {
      await openDetailModal(assetId);
    } catch (err) {
      showToast(err.message, true);
    }
  });

  refresh();
}

function initExcelPage() {
  const form = document.getElementById('excelImportForm');
  const fileInput = document.getElementById('excelFileInput');
  const dropzone = document.getElementById('excelDropzone');
  const selectedFileEl = document.getElementById('excelSelectedFile');
  if (!form || !fileInput || !dropzone) return;

  let selectedFile = null;

  const updateSelectedFileLabel = (file) => {
    if (!selectedFileEl) return;
    selectedFileEl.textContent = file ? `선택된 파일: ${file.name}` : '선택된 파일 없음';
  };

  const acceptFile = (file) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.xlsx')) {
      showToast('xlsx 파일만 업로드할 수 있습니다.', true);
      return;
    }
    selectedFile = file;
    updateSelectedFileLabel(file);
  };

  const preventDefaults = (event) => {
    event.preventDefault();
    event.stopPropagation();
  };

  ['dragenter', 'dragover', 'dragleave', 'drop'].forEach((eventName) => {
    dropzone.addEventListener(eventName, preventDefaults);
  });

  dropzone.addEventListener('click', () => fileInput.click());
  dropzone.addEventListener('dragenter', () => {
    dropzone.classList.add('dragover');
  });
  dropzone.addEventListener('dragover', () => {
    dropzone.classList.add('dragover');
  });
  dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'));
  dropzone.addEventListener('drop', (event) => {
    dropzone.classList.remove('dragover');
    const file = event.dataTransfer?.files?.[0];
    acceptFile(file);
  });

  fileInput.addEventListener('change', () => {
    const file = fileInput.files?.[0] || null;
    acceptFile(file);
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const file = selectedFile || fileInput.files?.[0];
    if (!file) return showToast('업로드할 파일을 선택하세요.', true);
    const fd = new FormData();
    fd.append('file', file);
    try {
      const result = await api('/api/v1/assets/import-excel', { method: 'POST', body: fd });
      showToast(`완료: ${result.imported_count}건 등록, ${result.skipped_count}건 건너뜀`);
      form.reset();
      selectedFile = null;
      updateSelectedFileLabel(null);
    } catch (e) {
      showToast(e.message, true);
    }
  });
}

function initLicenseExcelPage() {
  const form = document.getElementById('licenseExcelImportForm');
  const fileInput = document.getElementById('licenseExcelFileInput');
  const dropzone = document.getElementById('licenseExcelDropzone');
  const selectedFileEl = document.getElementById('licenseExcelSelectedFile');
  if (!form || !fileInput || !dropzone) return;

  let selectedFile = null;

  const updateSelectedFileLabel = (file) => {
    if (!selectedFileEl) return;
    selectedFileEl.textContent = file ? `선택된 파일: ${file.name}` : '선택된 파일 없음';
  };

  const acceptFile = (file) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.xlsx')) {
      showToast('xlsx 파일만 업로드할 수 있습니다.', true);
      return;
    }
    selectedFile = file;
    updateSelectedFileLabel(file);
  };

  const preventDefaults = (event) => {
    event.preventDefault();
    event.stopPropagation();
  };

  ['dragenter', 'dragover', 'dragleave', 'drop'].forEach((eventName) => {
    dropzone.addEventListener(eventName, preventDefaults);
  });

  dropzone.addEventListener('click', () => fileInput.click());
  dropzone.addEventListener('dragenter', () => {
    dropzone.classList.add('dragover');
  });
  dropzone.addEventListener('dragover', () => {
    dropzone.classList.add('dragover');
  });
  dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'));
  dropzone.addEventListener('drop', (event) => {
    dropzone.classList.remove('dragover');
    const file = event.dataTransfer?.files?.[0];
    acceptFile(file);
  });

  fileInput.addEventListener('change', () => {
    const file = fileInput.files?.[0] || null;
    acceptFile(file);
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const file = selectedFile || fileInput.files?.[0];
    if (!file) return showToast('업로드할 파일을 선택하세요.', true);
    const fd = new FormData();
    fd.append('file', file);
    try {
      const result = await api('/api/v1/licenses/import-excel', { method: 'POST', body: fd });
      showToast(`완료: ${result.imported_count}건 등록, ${result.skipped_count}건 건너뜀`);
      form.reset();
      selectedFile = null;
      updateSelectedFileLabel(null);
    } catch (e) {
      showToast(e.message, true);
    }
  });
}

function initLicenseCreatePage() {
  const form = document.getElementById('licenseForm');
  const statusSelect = document.getElementById('licenseStatus');
  if (!form) return;

  loadReferenceOptions({ licenseStatusSelect: statusSelect }).catch((e) => showToast(e.message, true));

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      const fd = new FormData(form);
      const payload = {
        software_name: fd.get('software_name'),
        license_key: fd.get('license_key'),
        seats_total: Number(fd.get('seats_total')),
        seats_used: Number(fd.get('seats_used') || 0),
        vendor_name: toNullable(fd.get('vendor_name')),
        purchase_date: toNullable(fd.get('purchase_date')),
        purchase_cost: toNullableNumber(fd.get('purchase_cost')),
        contract_start_date: toNullable(fd.get('contract_start_date')),
        contract_end_date: toNullable(fd.get('contract_end_date')),
        renewal_date: toNullable(fd.get('renewal_date')),
        notes: toNullable(fd.get('notes')),
        status: fd.get('status') || '사용중',
      };
      await api('/api/v1/licenses', { method: 'POST', body: JSON.stringify(payload) });
      showToast('라이선스가 등록되었습니다');
      form.reset();
    } catch (e) {
      showToast(e.message, true);
    }
  });
}

function initLicenseListPage() {
  const body = document.getElementById('licenseTableBody');
  const exportBtn = document.getElementById('licenseExportBtn');
  const refreshBtn = document.getElementById('refreshLicensesBtn');
  const searchInput = document.getElementById('licenseSearchInput');
  const statusFilter = document.getElementById('licenseStatusFilter');
  const sortBySelect = document.getElementById('licenseSortBySelect');
  const sortOrderSelect = document.getElementById('licenseSortOrderSelect');
  const memoModal = document.getElementById('licenseMemoModal');
  const memoForm = document.getElementById('licenseMemoForm');
  const memoInput = document.getElementById('licenseMemoInput');
  const memoCancelBtn = document.getElementById('licenseMemoCancelBtn');
  const detailModal = document.getElementById('licenseDetailModal');
  const detailBody = document.getElementById('licenseDetailBody');
  const detailCloseBtn = document.getElementById('licenseDetailCloseBtn');
  const detailPrintBtn = document.getElementById('licenseDetailPrintBtn');
  const editModal = document.getElementById('licenseEditModal');
  const editForm = document.getElementById('licenseEditForm');
  const editCancelBtn = document.getElementById('licenseEditCancelBtn');
  const historyModal = document.getElementById('licenseHistoryModal');
  const historyBody = document.getElementById('licenseHistoryBody');
  const historyCloseBtn = document.getElementById('licenseHistoryCloseBtn');
  if (!body) return;

  const dateSortFields = new Set(['purchase_date', 'contract_end_date', 'renewal_date']);
  const numberSortFields = new Set(['id', 'seats_total', 'seats_used', 'purchase_cost']);
  let cache = [];
  let licenseStatuses = [];
  const memoState = { licenseId: null };
  const detailState = { license: null };
  const editState = { licenseId: null };

  const statusBadge = (status) => {
    const code = status || '사용중';
    const label = licenseStatusLabelMap[code] || code;
    const klass = code === 'expired' || code === '만료' ? 'status-disposed' : 'status-in-stock';
    return `<span class="status-chip ${klass}">${label}</span>`;
  };

  const setLicenseStatusOptions = () => {
    if (statusFilter) {
      statusFilter.innerHTML =
        '<option value="">전체 상태</option>' +
        licenseStatuses.map((s) => `<option value="${s.name}">${s.description || s.name}</option>`).join('');
    }
    const editStatus = editForm?.elements?.status;
    if (editStatus) {
      editStatus.innerHTML = licenseStatuses.map((s) => `<option value="${s.name}">${s.description || s.name}</option>`).join('');
    }
  };

  const queryString = () => {
    const p = new URLSearchParams();
    if ((searchInput?.value || '').trim()) p.set('q', searchInput.value.trim());
    if (statusFilter?.value) p.set('status', statusFilter.value);
    p.set('sort_by', sortBySelect?.value || 'id');
    p.set('sort_order', sortOrderSelect?.value || 'desc');
    return p.toString();
  };

  const closeMemoModal = () => {
    memoModal?.classList.add('hidden');
    memoState.licenseId = null;
    memoForm?.reset();
  };

  const closeDetailModal = () => {
    detailModal?.classList.add('hidden');
    detailState.license = null;
    if (detailBody) detailBody.innerHTML = '';
  };

  const closeEditModal = () => {
    editModal?.classList.add('hidden');
    editState.licenseId = null;
    editForm?.reset();
  };

  const closeHistoryModal = () => {
    historyModal?.classList.add('hidden');
    if (historyBody) historyBody.innerHTML = '';
  };

  const fillEditForm = (license) => {
    if (!editForm) return;
    editState.licenseId = license.id;
    editForm.elements.software_name.value = license.software_name || '';
    editForm.elements.license_key.value = license.license_key || '';
    editForm.elements.seats_total.value = license.seats_total ?? '';
    editForm.elements.seats_used.value = license.seats_used ?? 0;
    editForm.elements.vendor_name.value = license.vendor_name || '';
    editForm.elements.purchase_date.value = license.purchase_date || '';
    editForm.elements.purchase_cost.value = license.purchase_cost ?? '';
    editForm.elements.contract_start_date.value = license.contract_start_date || '';
    editForm.elements.contract_end_date.value = license.contract_end_date || '';
    editForm.elements.renewal_date.value = license.renewal_date || '';
    editForm.elements.status.value = license.status || 'active';
    editForm.elements.notes.value = license.notes || '';
  };

  const renderDetail = (license) => {
    if (!detailBody) return;
    const statusClass = license.status === 'expired' || license.status === '만료' ? 'status-disposed' : 'status-in-stock';
    const basicRows = [
      ['ID', license.id],
      ['소프트웨어명', license.software_name],
      ['라이선스 키', license.license_key],
      ['상태', licenseStatusLabelMap[license.status] || license.status],
    ];
    const quantityRows = [
      ['총 라이선스 수량', formatNumberKR(license.seats_total)],
      ['사용 라이선스 수량', formatNumberKR(license.seats_used)],
      ['가용 라이선스 수량', formatNumberKR(Math.max(0, Number(license.seats_total || 0) - Number(license.seats_used || 0)))],
      ['벤더', license.vendor_name || '-'],
    ];
    const lifecycleRows = [
      ['구입일', formatDateKR(license.purchase_date)],
      ['구매금액', formatNumberKR(license.purchase_cost)],
      ['계약시작일', formatDateKR(license.contract_start_date)],
      ['계약종료일', formatDateKR(license.contract_end_date)],
      ['갱신일', formatDateKR(license.renewal_date)],
    ];
    const rowHtml = (rows) =>
      rows.map(([k, v]) => `<div class="detail-item"><div class="detail-label">${k}</div><div class="detail-value">${v}</div></div>`).join('');

    detailBody.innerHTML = `
      <section class="report-head">
        <div class="report-title-row">
          <h4 class="report-title">${license.software_name}</h4>
          <span class="status-chip ${statusClass}">${licenseStatusLabelMap[license.status] || license.status}</span>
        </div>
        <div class="report-meta">
          <article class="meta-card"><div class="meta-label">라이선스 키</div><div class="meta-value">${license.license_key}</div></article>
          <article class="meta-card"><div class="meta-label">벤더</div><div class="meta-value">${license.vendor_name || '-'}</div></article>
          <article class="meta-card"><div class="meta-label">사용/총 수량</div><div class="meta-value">${formatNumberKR(license.seats_used)} / ${formatNumberKR(license.seats_total)}</div></article>
          <article class="meta-card"><div class="meta-label">가용 수량</div><div class="meta-value">${formatNumberKR(Math.max(0, Number(license.seats_total || 0) - Number(license.seats_used || 0)))}</div></article>
        </div>
      </section>
      <div class="report-scroll">
        <div class="report-columns">
          <div class="report-col">
            <section class="report-section">
              <h4>기본 정보</h4>
              <div class="section-body">${rowHtml(basicRows)}</div>
            </section>
            <section class="report-section">
              <h4>수량 정보</h4>
              <div class="section-body">${rowHtml(quantityRows)}</div>
            </section>
          </div>
          <div class="report-col">
            <section class="report-section">
              <h4>생명주기 정보</h4>
              <div class="section-body">${rowHtml(lifecycleRows)}</div>
            </section>
            <section class="report-section">
              <h4>메모</h4>
              <div class="section-body"><div class="detail-value">${license.notes || '-'}</div></div>
            </section>
          </div>
        </div>
      </div>
    `;
  };

  const openDetailModal = async (licenseId) => {
    const license = await api(`/api/v1/licenses/${licenseId}`);
    detailState.license = license;
    renderDetail(license);
    detailModal?.classList.remove('hidden');
  };

  const apply = () => {
    let rows = [...cache];
    const q = (searchInput?.value || '').trim().toLowerCase();
    const status = statusFilter?.value || '';
    const sortBy = sortBySelect?.value || 'id';
    const sortOrder = sortOrderSelect?.value || 'desc';

    if (q) {
      rows = rows.filter((l) => {
        const haystack = [l.software_name, l.license_key, l.vendor_name, l.notes].join(' ').toLowerCase();
        return haystack.includes(q);
      });
    }
    if (status) rows = rows.filter((l) => l.status === status);

    rows.sort((a, b) => {
      let av = a[sortBy];
      let bv = b[sortBy];
      if (numberSortFields.has(sortBy)) {
        av = Number(av || 0);
        bv = Number(bv || 0);
      } else if (dateSortFields.has(sortBy)) {
        av = av ? new Date(av).getTime() : -Infinity;
        bv = bv ? new Date(bv).getTime() : -Infinity;
      } else {
        av = String(av || '').toLowerCase();
        bv = String(bv || '').toLowerCase();
      }
      if (av < bv) return sortOrder === 'asc' ? -1 : 1;
      if (av > bv) return sortOrder === 'asc' ? 1 : -1;
      return 0;
    });

    body.innerHTML = rows
      .map((l) => {
        const available = Math.max(0, Number(l.seats_total || 0) - Number(l.seats_used || 0));
        const encodedNotes = encodeURIComponent(l.notes || '');
        const memoBtn = `<button class="ghost memo-btn ${l.notes ? 'has-note' : ''}" data-action="memo" data-id="${l.id}" data-notes="${encodedNotes}">📝 메모</button>`;
        const actionBtns = `
          <div class="ref-actions">
            <button class="ghost" data-action="edit" data-id="${l.id}">✏️ 수정</button>
            <button class="ghost" data-action="history" data-id="${l.id}">🕘 이력</button>
          </div>`;
        return `
          <tr class="asset-row-clickable" data-license-id="${l.id}">
            <td>${l.id}</td>
            <td>${l.software_name}</td>
            <td><code>${l.license_key}</code></td>
            <td>${l.vendor_name || '-'}</td>
            <td>${statusBadge(l.status)}</td>
            <td>${formatNumberKR(l.seats_used)}/${formatNumberKR(l.seats_total)}</td>
            <td>${formatNumberKR(available)}</td>
            <td>${formatDateKR(l.purchase_date)}</td>
            <td>${formatNumberKR(l.purchase_cost)}</td>
            <td>${formatDateKR(l.contract_end_date)}</td>
            <td>${formatDateKR(l.renewal_date)}</td>
            <td>${memoBtn}</td>
            <td>${actionBtns}</td>
          </tr>
        `;
      })
      .join('');
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="13" class="page-sub">조건에 맞는 라이선스가 없습니다.</td></tr>';
    }
  };

  body.addEventListener('click', async (event) => {
    const target = event.target;
    if (!(target instanceof Element)) return;
    const button = target.closest('button');
    if (button instanceof HTMLButtonElement) {
      const id = button.dataset.id;
      const action = button.dataset.action;
      if (!id || !action) return;
      try {
        if (action === 'memo') {
          memoState.licenseId = Number(id);
          memoInput.value = decodeURIComponent(button.dataset.notes || '');
          memoModal?.classList.remove('hidden');
          memoInput?.focus();
        } else if (action === 'edit') {
          const license = await api(`/api/v1/licenses/${id}`);
          fillEditForm(license);
          editModal?.classList.remove('hidden');
        } else if (action === 'history') {
          const history = await api(`/api/v1/licenses/${id}/history`);
          if (!historyBody) return;
          historyBody.innerHTML = history
            .map((row) => {
              const details = Object.values(row.changes || {})
                .map((change) => `${change.label}: ${change.from ?? '-'} → ${change.to ?? '-'}`)
                .join('<br/>');
              return `<tr>
                <td>${formatDateTimeKR(row.changed_at)}</td>
                <td>${row.changed_summary || '-'}</td>
                <td>${details || '-'}</td>
              </tr>`;
            })
            .join('');
          if (!history.length) {
            historyBody.innerHTML = '<tr><td colspan="3" class="page-sub">변경 이력이 없습니다.</td></tr>';
          }
          historyModal?.classList.remove('hidden');
        }
      } catch (e) {
        showToast(e.message, true);
      }
      return;
    }

    const row = target.closest('tr[data-license-id]');
    if (!row) return;
    try {
      await openDetailModal(Number(row.dataset.licenseId));
    } catch (e) {
      showToast(e.message, true);
    }
  });

  memoModal?.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closeLicenseMemo === '1') closeMemoModal();
  });
  editModal?.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closeLicenseEdit === '1') closeEditModal();
  });
  historyModal?.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closeLicenseHistory === '1') closeHistoryModal();
  });
  memoCancelBtn?.addEventListener('click', closeMemoModal);
  editCancelBtn?.addEventListener('click', closeEditModal);
  historyCloseBtn?.addEventListener('click', closeHistoryModal);
  memoForm?.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!memoState.licenseId) return;
    try {
      await api(`/api/v1/licenses/${memoState.licenseId}/memo`, {
        method: 'PATCH',
        body: JSON.stringify({ notes: toNullable(memoInput.value) }),
      });
      showToast('메모가 저장되었습니다');
      closeMemoModal();
      await refresh();
    } catch (e) {
      showToast(e.message, true);
    }
  });
  editForm?.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!editState.licenseId) return;
    try {
      const fd = new FormData(editForm);
      const payload = {
        software_name: fd.get('software_name'),
        license_key: fd.get('license_key'),
        seats_total: Number(fd.get('seats_total')),
        seats_used: Number(fd.get('seats_used')),
        vendor_name: toNullable(fd.get('vendor_name')),
        purchase_date: toNullable(fd.get('purchase_date')),
        purchase_cost: toNullableNumber(fd.get('purchase_cost')),
        contract_start_date: toNullable(fd.get('contract_start_date')),
        contract_end_date: toNullable(fd.get('contract_end_date')),
        renewal_date: toNullable(fd.get('renewal_date')),
        notes: toNullable(fd.get('notes')),
        status: fd.get('status'),
      };
      await api(`/api/v1/licenses/${editState.licenseId}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
      showToast('라이선스 정보가 수정되었습니다');
      closeEditModal();
      await refresh();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  detailModal?.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closeLicenseDetail === '1') closeDetailModal();
  });
  detailCloseBtn?.addEventListener('click', closeDetailModal);
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && memoModal && !memoModal.classList.contains('hidden')) closeMemoModal();
    if (event.key === 'Escape' && detailModal && !detailModal.classList.contains('hidden')) closeDetailModal();
    if (event.key === 'Escape' && editModal && !editModal.classList.contains('hidden')) closeEditModal();
    if (event.key === 'Escape' && historyModal && !historyModal.classList.contains('hidden')) closeHistoryModal();
  });
  detailPrintBtn?.addEventListener('click', () => {
    if (!detailState.license || !detailBody) return;
    const printWin = window.open('', '_blank', 'width=900,height=700');
    if (!printWin) return;
    printWin.document.write(`
      <!doctype html>
      <html lang="ko">
      <head><meta charset="utf-8"><title>라이선스 상세정보</title>
      <style>
        body{font-family:Arial,sans-serif;padding:20px;color:#1a1f26}
        h1{font-size:20px;margin:0 0 14px}
        .report-head{border:1px solid #d6e2f1;border-radius:10px;padding:12px;background:#f6f9ff;margin-bottom:10px}
        .report-title-row{display:flex;justify-content:space-between;align-items:center;gap:10px}
        .report-title{margin:0;font-size:18px}
        .status-chip{display:inline-flex;border:1px solid #9dbde3;background:#e5f1ff;color:#123f6d;border-radius:999px;padding:3px 10px;font-size:12px;font-weight:700}
        .report-meta{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:8px}
        .meta-card{border:1px solid #d7e3f2;border-radius:8px;background:#fff;padding:8px}
        .meta-label{font-size:11px;color:#64758a}
        .meta-value{font-weight:700;margin-top:3px}
        .report-section{border:1px solid #d7e3f2;border-radius:10px;overflow:hidden;margin-bottom:8px}
        .report-section h4{margin:0;padding:8px 10px;background:#f4f8ff;border-bottom:1px solid #dfe8f4;font-size:13px}
        .section-body{padding:10px}
        .report-sections{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
        .detail-item{display:grid;grid-template-columns:120px 1fr;gap:10px;border-bottom:1px solid #ebeff5;padding:7px 0}
        .detail-label{color:#66798f;font-size:12px}
        .detail-value{font-weight:600}
      </style></head>
      <body><h1>라이선스 상세정보</h1><div>${detailBody.innerHTML}</div></body></html>
    `);
    printWin.document.close();
    printWin.focus();
    printWin.print();
  });

  const refresh = async () => {
    try {
      const prevStatus = statusFilter?.value || '';
      licenseStatuses = await api('/api/v1/license-statuses');
      setLicenseStatusOptions();
      if (statusFilter && prevStatus) statusFilter.value = prevStatus;
      cache = await api(`/api/v1/licenses?${queryString()}`);
      apply();
    } catch (e) {
      showToast(e.message, true);
    }
  };

  [searchInput, statusFilter, sortBySelect, sortOrderSelect].forEach((el) => {
    el?.addEventListener('input', apply);
    el?.addEventListener('change', apply);
  });
  exportBtn?.addEventListener('click', (event) => {
    event.preventDefault();
    window.location.href = `/api/v1/licenses/export-excel?${queryString()}`;
  });
  refreshBtn?.addEventListener('click', refresh);
  refresh();
}

function bootstrap() {
  setActiveMenu();
  const page = document.body.dataset.page;
  if (page === 'dashboard') initDashboard();
  if (page === 'reference') initReferencePage();
  if (page === 'asset-create') initAssetCreatePage();
  if (page === 'asset-list') initAssetListPage();
  if (page === 'excel') initExcelPage();
  if (page === 'license-excel') initLicenseExcelPage();
  if (page === 'license-create') initLicenseCreatePage();
  if (page === 'license-list') initLicenseListPage();
}

bootstrap();
