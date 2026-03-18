(function () {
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

  const licenseToneLabelMap = {
    default: '기본',
    info: '정보',
    success: '정상',
    warning: '주의',
    danger: '위험',
  };

  const licenseToneClassMap = {
    default: 'status-default',
    info: 'status-assigned',
    success: 'status-in-stock',
    warning: 'status-maintenance',
    danger: 'status-disposed',
  };
  const referenceToneClassMap = { ...licenseToneClassMap };
  const assetStatusToneBySystemKey = {
    in_stock: 'success',
    assigned: 'info',
    maintenance: 'warning',
    retired: 'default',
    disposed: 'danger',
  };
  const assetStatusSystemKeyLabelMap = {
    in_stock: '재고/보관',
    assigned: '운영/할당',
    maintenance: '유지보수',
    retired: '퇴역',
    disposed: '폐기',
  };
  const stockTypeSystemKeyLabelMap = {
    in_stock: '재고',
    assigned: '사용중',
    maintenance: '수리/점검',
    retired: '퇴역',
    disposed: '폐기 예정',
  };
  const assetStatusSystemKeyOptions = Object.entries(assetStatusSystemKeyLabelMap).map(([value, label]) => ({ value, label }));
  const stockTypeSystemKeyOptions = Object.entries(stockTypeSystemKeyLabelMap).map(([value, label]) => ({ value, label }));
  const assetStatusSystemKeyAliases = {
    instock: 'in_stock',
    stock: 'in_stock',
    재고: 'in_stock',
    유휴: 'in_stock',
    assigned: 'assigned',
    inuse: 'assigned',
    사용중: 'assigned',
    할당됨: 'assigned',
    운영: 'assigned',
    maintenance: 'maintenance',
    유지보수: 'maintenance',
    수리중: 'maintenance',
    retired: 'retired',
    decommissioned: 'retired',
    퇴역: 'retired',
    disposed: 'disposed',
    폐기: 'disposed',
  };
  const stockTypeSystemKeyAliases = {
    instock: 'in_stock',
    stock: 'in_stock',
    재고: 'in_stock',
    유휴: 'in_stock',
    assigned: 'assigned',
    inuse: 'assigned',
    사용중: 'assigned',
    운영: 'assigned',
    maintenance: 'maintenance',
    수리중: 'maintenance',
    유지보수: 'maintenance',
    retired: 'retired',
    퇴역: 'retired',
    폐기예정: 'disposed',
    disposed: 'disposed',
    폐기: 'disposed',
  };

  function normalizeReferenceLookupKey(value) {
    const normalized = String(value || '')
      .trim()
      .toLowerCase()
      .replaceAll('_', ' ')
      .replaceAll('-', ' ');
    return normalized.split(/\s+/).join('');
  }

  function normalizeAssetStatusSystemKey(value) {
    return assetStatusSystemKeyAliases[normalizeReferenceLookupKey(value)] || null;
  }

  function normalizeStockTypeSystemKey(value) {
    return stockTypeSystemKeyAliases[normalizeReferenceLookupKey(value)] || null;
  }

  function getReferenceToneClass(tone) {
    return referenceToneClassMap[String(tone || '').trim()] || referenceToneClassMap.default;
  }

  function findNamedReference(rows, name) {
    const target = String(name || '').trim();
    if (!target || !Array.isArray(rows)) return null;
    return rows.find((row) => String(row?.name || '').trim() === target) || null;
  }

  function getAssetStatusTone(statusValue, assetStatuses = []) {
    const row = findNamedReference(assetStatuses, statusValue);
    const explicitTone = String(row?.badge_tone || '').trim();
    if (explicitTone) return explicitTone;
    const systemKey = normalizeAssetStatusSystemKey(row?.system_key) || normalizeAssetStatusSystemKey(statusValue);
    return assetStatusToneBySystemKey[systemKey] || 'default';
  }

  function getAssetStatusBadgeClass(statusValue, assetStatuses = []) {
    return getReferenceToneClass(getAssetStatusTone(statusValue, assetStatuses));
  }

  const commonNavLinks = [
    { href: '/landing', label: '🏠 처음 페이지' },
    { href: '/app', label: '📊 대시보드', nav: 'dashboard' },
    { href: '/app/reference-groups', label: '🗂 기준정보 그룹 관리', nav: 'reference-groups' },
    { href: '/app/reference', label: '🧩 기준정보 관리', nav: 'reference' },
    { href: '/app/assets/new', label: '📝 자산 등록', nav: 'asset-create' },
    { href: '/app/assets', label: '📦 자산 조회', nav: 'asset-list' },
    { href: '/app/excel', label: '📁 자산 엑셀관리', nav: 'excel' },
    { href: '/app/licenses', label: '🪪 라이선스 등록', nav: 'license-create' },
    { href: '/app/licenses/list', label: '📋 라이선스 조회', nav: 'license-list' },
    { href: '/app/licenses/excel', label: '🧾 라이선스 엑셀관리', nav: 'license-excel' },
    { href: '/app/help', label: '📘 도움말', nav: 'help' },
  ];
  const SIDEBAR_COLLAPSED_KEY = 'itam_sidebar_collapsed';

  function showToast(message, isError = false) {
    if (!toastEl) return;
    toastEl.textContent = message;
    toastEl.classList.remove('hidden');
    toastEl.style.background = isError ? '#7d1f1f' : '#122b46';
    setTimeout(() => toastEl.classList.add('hidden'), 2800);
  }

  function ensureGlobalConfirmModal() {
    let modal = document.getElementById('globalConfirmModal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'globalConfirmModal';
    modal.className = 'modal hidden';
    modal.innerHTML = `
      <div class="modal-backdrop" data-close-global-confirm="1"></div>
      <div class="modal-dialog">
        <button type="button" class="modal-close-x" id="globalConfirmCloseBtn" aria-label="닫기">✕</button>
        <h3>확인</h3>
        <p id="globalConfirmMessage" class="page-sub">계속 진행할까요?</p>
        <div class="modal-actions">
          <button type="button" class="ghost" id="globalConfirmCancelBtn">취소</button>
          <button type="button" id="globalConfirmOkBtn">확인</button>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    return modal;
  }

  function openConfirmModal(message, okLabel = '확인') {
    return new Promise((resolve) => {
      const modal = ensureGlobalConfirmModal();
      const titleEl = modal.querySelector('h3');
      const msgEl = document.getElementById('globalConfirmMessage');
      const cancelBtn = document.getElementById('globalConfirmCancelBtn');
      const okBtn = document.getElementById('globalConfirmOkBtn');
      const closeBtn = document.getElementById('globalConfirmCloseBtn');
      const backdrop = modal.querySelector('[data-close-global-confirm="1"]');
      if (
        !(msgEl instanceof HTMLElement) ||
        !(cancelBtn instanceof HTMLElement) ||
        !(okBtn instanceof HTMLElement) ||
        !(closeBtn instanceof HTMLElement) ||
        !(backdrop instanceof HTMLElement)
      ) {
        resolve(false);
        return;
      }
      msgEl.textContent = String(message || '');
      if (titleEl instanceof HTMLElement) titleEl.textContent = '확인';
      okBtn.textContent = okLabel;
      const close = (result) => {
        modal.classList.add('hidden');
        backdrop.removeEventListener('click', onBackdrop);
        cancelBtn.removeEventListener('click', onCancel);
        okBtn.removeEventListener('click', onOk);
        closeBtn.removeEventListener('click', onClose);
        document.removeEventListener('keydown', onKeyDown);
        resolve(result);
      };
      const onBackdrop = () => close(false);
      const onCancel = () => close(false);
      const onClose = () => close(false);
      const onOk = () => close(true);
      const onKeyDown = (event) => {
        if (event.key === 'Escape' && !modal.classList.contains('hidden')) close(false);
      };
      backdrop.addEventListener('click', onBackdrop);
      cancelBtn.addEventListener('click', onCancel);
      okBtn.addEventListener('click', onOk);
      closeBtn.addEventListener('click', onClose);
      document.addEventListener('keydown', onKeyDown);
      modal.classList.remove('hidden');
      okBtn.focus();
    });
  }

  function openAlertModal(message, title = '안내') {
    return new Promise((resolve) => {
      const modal = ensureGlobalConfirmModal();
      const msgEl = document.getElementById('globalConfirmMessage');
      const cancelBtn = document.getElementById('globalConfirmCancelBtn');
      const okBtn = document.getElementById('globalConfirmOkBtn');
      const closeBtn = document.getElementById('globalConfirmCloseBtn');
      const titleEl = modal.querySelector('h3');
      const backdrop = modal.querySelector('[data-close-global-confirm="1"]');
      if (
        !(msgEl instanceof HTMLElement) ||
        !(cancelBtn instanceof HTMLElement) ||
        !(okBtn instanceof HTMLElement) ||
        !(closeBtn instanceof HTMLElement) ||
        !(backdrop instanceof HTMLElement)
      ) {
        resolve(false);
        return;
      }
      if (titleEl instanceof HTMLElement) titleEl.textContent = title;
      msgEl.textContent = String(message || '');
      cancelBtn.classList.add('hidden');
      okBtn.textContent = '확인';
      const close = () => {
        modal.classList.add('hidden');
        cancelBtn.classList.remove('hidden');
        backdrop.removeEventListener('click', onBackdrop);
        okBtn.removeEventListener('click', onOk);
        closeBtn.removeEventListener('click', onClose);
        document.removeEventListener('keydown', onKeyDown);
        resolve(true);
      };
      const onBackdrop = () => close();
      const onOk = () => close();
      const onClose = () => close();
      const onKeyDown = (event) => {
        if (event.key === 'Escape' && !modal.classList.contains('hidden')) close();
      };
      backdrop.addEventListener('click', onBackdrop);
      okBtn.addEventListener('click', onOk);
      closeBtn.addEventListener('click', onClose);
      document.addEventListener('keydown', onKeyDown);
      modal.classList.remove('hidden');
      okBtn.focus();
    });
  }

  function getCookie(name) {
    const prefix = `${name}=`;
    const parts = document.cookie ? document.cookie.split(';') : [];
    for (const part of parts) {
      const item = part.trim();
      if (item.startsWith(prefix)) {
        return decodeURIComponent(item.slice(prefix.length));
      }
    }
    return '';
  }

  function isWriteMethod(method) {
    return method === 'POST' || method === 'PATCH' || method === 'PUT' || method === 'DELETE';
  }

  async function api(path, options = {}) {
    const method = String(options.method || 'GET').toUpperCase();
    const isFormData = options.body instanceof FormData;
    const headers = isFormData ? { ...(options.headers || {}) } : { 'content-type': 'application/json', ...(options.headers || {}) };
    if (isWriteMethod(method)) {
      const csrfToken = getCookie('itam_csrf');
      if (csrfToken && !headers['X-CSRF-Token'] && !headers['x-csrf-token']) {
        headers['X-CSRF-Token'] = csrfToken;
      }
    }
    const fetchOptions = { headers, ...options };
    if (method === 'GET' && !Object.prototype.hasOwnProperty.call(fetchOptions, 'cache')) fetchOptions.cache = 'no-store';
    const response = await fetch(path, fetchOptions);
    if (response.status === 401) {
      window.location.href = '/login';
      throw new Error('로그인이 필요합니다.');
    }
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

  function applyCommonSidebarNav() {
    const nav = document.querySelector('.nav-group');
    if (!nav) return;
    nav.replaceChildren();
    for (const item of commonNavLinks) {
      const link = document.createElement('a');
      link.className = 'nav-link';
      link.href = item.href;
      if (item.nav) link.dataset.nav = item.nav;
      link.textContent = item.label;
      nav.append(link);
    }
  }

  function initSidebarToggle() {
    const layout = document.querySelector('.console-layout');
    const sidebar = document.querySelector('.sidebar');
    const main = document.querySelector('.main');
    if (!layout || !sidebar || !main) return;

    let toggleBtn = document.getElementById('sidebarToggleBtn');
    if (!toggleBtn) {
      toggleBtn = document.createElement('button');
      toggleBtn.type = 'button';
      toggleBtn.id = 'sidebarToggleBtn';
      toggleBtn.className = 'sidebar-toggle-btn';
      main.appendChild(toggleBtn);
    }

    const applyState = (collapsed) => {
      document.body.classList.toggle('sidebar-collapsed', collapsed);
      toggleBtn.textContent = collapsed ? '☰ 메뉴 열기' : '✕ 메뉴 닫기';
      toggleBtn.setAttribute('aria-label', collapsed ? '메뉴 열기' : '메뉴 닫기');
      toggleBtn.setAttribute('aria-expanded', String(!collapsed));
    };

    let collapsed = false;
    try {
      collapsed = localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === '1';
    } catch (_) {}
    applyState(collapsed);

    toggleBtn.addEventListener('click', () => {
      collapsed = !collapsed;
      applyState(collapsed);
      try {
        localStorage.setItem(SIDEBAR_COLLAPSED_KEY, collapsed ? '1' : '0');
      } catch (_) {}
    });
  }

  function escapeHtml(value) {
    return String(value ?? '')
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
      .replaceAll("'", '&#39;');
  }

  function formatSessionRemaining(seconds) {
    const safe = Math.max(0, Number(seconds || 0));
    const hours = Math.floor(safe / 3600);
    const minutes = Math.floor((safe % 3600) / 60);
    const secs = safe % 60;
    if (hours > 0) return `${hours}시간 ${minutes}분 ${secs}초`;
    return `${minutes}분 ${secs}초`;
  }

  window.ITAMCommon = {
    toastEl,
    statusLabelMap,
    assetTypeLabelMap,
    licenseStatusLabelMap,
    licenseToneLabelMap,
    licenseToneClassMap,
    referenceToneClassMap,
    assetStatusSystemKeyLabelMap,
    stockTypeSystemKeyLabelMap,
    assetStatusSystemKeyOptions,
    stockTypeSystemKeyOptions,
    normalizeAssetStatusSystemKey,
    normalizeStockTypeSystemKey,
    getReferenceToneClass,
    getAssetStatusTone,
    getAssetStatusBadgeClass,
    commonNavLinks,
    SIDEBAR_COLLAPSED_KEY,
    showToast,
    ensureGlobalConfirmModal,
    openConfirmModal,
    openAlertModal,
    api,
    toNullable,
    toNullableNumber,
    formatNumberKR,
    formatDateKR,
    formatDateTimeKR,
    setActiveMenu,
    applyCommonSidebarNav,
    initSidebarToggle,
    escapeHtml,
    formatSessionRemaining,
  };
})();
