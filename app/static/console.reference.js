if (!window.ITAMCommon) {
  throw new Error('console.common.js is required before console.reference.js');
}

const {
  licenseToneLabelMap,
  assetStatusSystemKeyOptions,
  stockTypeSystemKeyOptions,
} = window.ITAMCommon;

function initReferencePage() {
  const categoryList = document.getElementById('refCategoryList');
  const vendorList = document.getElementById('refVendorList');
  const locationList = document.getElementById('refLocationList');
  const workGroupList = document.getElementById('refWorkGroupList');
  const stockTypeList = document.getElementById('refStockTypeList');
  const assetTypeList = document.getElementById('refAssetTypeList');
  const assetStatusList = document.getElementById('refAssetStatusList');
  const licenseStatusList = document.getElementById('refLicenseStatusList');
  const renewalCycleList = document.getElementById('refRenewalCycleList');
  const tabMenu = document.getElementById('referenceTabMenu');
  const tabPanels = document.getElementById('referenceTabPanels');
  const referenceCard = tabMenu?.closest('.card') || null;
  const editModal = document.getElementById('refEditModal');
  const editForm = document.getElementById('refEditForm');
  const editNameInput = document.getElementById('refEditName');
  const editCancelBtn = document.getElementById('refEditCancelBtn');
  const editState = { type: null, id: null };
  let customTabs = [];
  let referenceGroupOrder = [];
  let tabBaseLabel = {
    'asset-type': '자산 유형',
    'asset-status': '상태',
    'license-status': '라이선스 상태',
    'renewal-cycle': '갱신주기',
    category: '카테고리',
    vendor: '벤더',
    location: '위치',
    'work-group': '업무그룹',
    'stock-type': '재고 형태',
  };
  let defaultTabOrder = ['asset-type', 'asset-status', 'license-status', 'renewal-cycle', 'category', 'vendor', 'location', 'work-group', 'stock-type'];
  const defaultGroupToken = (tabKey) => `default:${tabKey}`;
  const customGroupToken = (tabId) => `custom:${tabId}`;
  const toneOptions = Object.entries(licenseToneLabelMap).map(([value, label]) => ({ value, label }));

  const createMetaSelect = ({ options, selectedValue = '', placeholder, action, refType, refId }) => {
    const select = document.createElement('select');
    select.className = 'ref-meta-select';
    select.dataset.refType = refType;
    select.dataset.refId = String(refId);
    select.dataset.action = action;
    const defaultOption = document.createElement('option');
    defaultOption.value = '';
    defaultOption.textContent = placeholder;
    select.append(defaultOption);
    options.forEach((optionRow) => {
      const option = document.createElement('option');
      option.value = String(optionRow.value || '');
      option.textContent = String(optionRow.label || optionRow.value || '');
      if (String(selectedValue || '') === option.value) option.selected = true;
      select.append(option);
    });
    return select;
  };

  const applyTabTitles = () => {
    Object.entries(tabBaseLabel).forEach(([tabKey, title]) => {
      const heading = document.querySelector(`h2[data-tab-title="${tabKey}"]`);
      if (heading) heading.textContent = title;
    });
  };

  const applyDefaultTabOrder = () => {
    if (!tabMenu) return;
    const panelParent = tabPanels || referenceCard;
    const visible = new Set(defaultTabOrder);
    Object.keys(tabBaseLabel).forEach((tabKey) => {
      const btn = tabMenu.querySelector(`.tab-btn[data-tab="${tabKey}"]`);
      const panel = document.querySelector(`.tab-panel[data-panel="${tabKey}"]`);
      const isVisible = visible.has(tabKey);
      if (btn) btn.style.display = isVisible ? '' : 'none';
      if (panel) panel.style.display = isVisible ? '' : 'none';
    });
    defaultTabOrder.forEach((tabKey) => {
      const btn = tabMenu.querySelector(`.tab-btn[data-tab="${tabKey}"]`);
      if (btn) tabMenu.appendChild(btn);
      const panel = document.querySelector(`.tab-panel[data-panel="${tabKey}"]`);
      if (panel && panelParent) panelParent.appendChild(panel);
    });
  };

  const normalizeActiveTab = (preferredTab) => {
    if (!tabMenu) return;
    const visibleButtons = Array.from(tabMenu.querySelectorAll('.tab-btn')).filter((btn) => btn.style.display !== 'none');
    if (visibleButtons.length === 0) return;
    const preferred = preferredTab ? tabMenu.querySelector(`.tab-btn[data-tab="${preferredTab}"]`) : null;
    const active = tabMenu.querySelector('.tab-btn.active');
    let target = null;
    if (preferred instanceof HTMLButtonElement && preferred.style.display !== 'none') target = preferred;
    else if (active instanceof HTMLButtonElement && active.style.display !== 'none') target = active;
    else target = visibleButtons[0];

    tabMenu.querySelectorAll('.tab-btn').forEach((btn) => btn.classList.remove('active'));
    target.classList.add('active');
    const tab = target.dataset.tab;
    document.querySelectorAll('.tab-panel').forEach((panel) => panel.classList.remove('active'));
    const selected = tab ? document.querySelector(`.tab-panel[data-panel="${tab}"]`) : null;
    if (selected) selected.classList.add('active');
  };

  const applyReferenceGroupOrder = () => {
    if (!tabMenu || !referenceCard) return;
    const panelParent = tabPanels || referenceCard;
    const visibleDefaultTokens = defaultTabOrder.map((tabKey) => defaultGroupToken(tabKey));
    const customTokenMap = new Map(customTabs.map((tab) => [customGroupToken(tab.id), tab.key]));
    const fallbackTokens = [...visibleDefaultTokens, ...Array.from(customTokenMap.keys())];
    const orderedTokens = [];
    referenceGroupOrder.forEach((token) => {
      const normalized = String(token || '');
      if (fallbackTokens.includes(normalized) && !orderedTokens.includes(normalized)) orderedTokens.push(normalized);
    });
    fallbackTokens.forEach((token) => {
      if (!orderedTokens.includes(token)) orderedTokens.push(token);
    });
    orderedTokens.forEach((token) => {
      const tabKey = token.startsWith('default:') ? token.slice('default:'.length) : customTokenMap.get(token);
      if (!tabKey) return;
      const btn = tabMenu.querySelector(`.tab-btn[data-tab="${tabKey}"]`);
      if (btn) tabMenu.appendChild(btn);
      const panel = document.querySelector(`.tab-panel[data-panel="${tabKey}"]`);
      if (panel) panelParent.appendChild(panel);
    });
  };

  const updateTabCounts = (counts) => {
    if (!tabMenu) return;
    tabMenu.querySelectorAll('.tab-btn').forEach((btn) => {
      const tab = btn.dataset.tab;
      if (!tab) return;
      const customTab = customTabs.find((item) => item.key === tab);
      const base = customTab?.name || tabBaseLabel[tab] || (btn.textContent || '').replace(/\s*\(\d+\)\s*$/, '');
      const count = counts[tab];
      btn.textContent = typeof count === 'number' ? `${base} (${count})` : base;
    });
  };

  const refreshTabLabels = async () => {
    try {
      const [labelResp, orderResp, groupOrderResp] = await Promise.all([
        api('/api/v1/reference-tabs/labels'),
        api('/api/v1/reference-tabs/order'),
        api('/api/v1/reference-groups/order'),
      ]);
      tabBaseLabel = { ...tabBaseLabel, ...(labelResp?.labels || {}) };
      if (Array.isArray(orderResp?.order) && orderResp.order.length > 0) defaultTabOrder = orderResp.order;
      referenceGroupOrder = Array.isArray(groupOrderResp?.order) ? groupOrderResp.order.map((item) => String(item || '')) : [];
      applyDefaultTabOrder();
      applyTabTitles();
      applyReferenceGroupOrder();
      normalizeActiveTab();
    } catch (e) {
      showToast(e.message, true);
    }
  };

  const isCustomItemType = (type) => typeof type === 'string' && type.startsWith('custom-items:');
  const customTabIdFromType = (type) => {
    if (!isCustomItemType(type)) return null;
    const [, idPart] = type.split(':');
    const tabId = Number(idPart);
    return Number.isFinite(tabId) ? tabId : null;
  };

  const renderCustomTabPanels = (preferredTab) => {
    if (!tabMenu) return;
    const panelParent = tabPanels || referenceCard;
    const prevActiveTab = tabMenu.querySelector('.tab-btn.active')?.dataset.tab || null;
    tabMenu.querySelectorAll('.tab-btn[data-custom-tab="1"]').forEach((el) => el.remove());
    document.querySelectorAll('.tab-panel[data-custom-tab="1"]').forEach((el) => el.remove());
    const anchorPanel = document.querySelector('.tab-panel[data-panel="stock-type"]');
    let insertAfter = anchorPanel;
    customTabs.forEach((tab) => {
      const button = document.createElement('button');
      button.className = 'tab-btn';
      button.dataset.tab = tab.key;
      button.dataset.customTab = '1';
      button.textContent = tab.name;
      tabMenu.appendChild(button);

      const panel = document.createElement('div');
      panel.className = 'tab-panel';
      panel.dataset.panel = tab.key;
      panel.dataset.customTab = '1';
      panel.dataset.customTabId = String(tab.id);
      const title = document.createElement('h2');
      title.textContent = tab.name;
      const guide = document.createElement('p');
      guide.className = 'guide-text';
      guide.textContent = '기준정보 새 그룹 탭입니다. 항목을 추가해 분류 코드로 활용할 수 있습니다.';
      const form = document.createElement('form');
      form.className = 'inline-form custom-item-form';
      form.dataset.customTabId = String(tab.id);
      const input = document.createElement('input');
      input.name = 'name';
      input.placeholder = '항목명';
      input.required = true;
      const addBtn = document.createElement('button');
      addBtn.type = 'submit';
      addBtn.textContent = '➕ 추가';
      form.append(input, addBtn);
      const list = document.createElement('ul');
      list.className = 'list';
      list.id = `refCustomList-${tab.id}`;
      panel.append(title, guide, form, list);
      if (insertAfter?.parentElement) {
        insertAfter.parentElement.insertBefore(panel, insertAfter.nextSibling);
        insertAfter = panel;
      } else if (panelParent) {
        panelParent.appendChild(panel);
        insertAfter = panel;
      }
    });
    applyReferenceGroupOrder();
    normalizeActiveTab(preferredTab || prevActiveTab);
  };

  const renderReferenceList = (el, items, type) => {
    if (!el) return;
    el.replaceChildren();
    const makeActionBtn = (label, title, attrs, className = 'ghost', disabled = false) => {
      const btn = document.createElement('button');
      btn.className = className;
      btn.title = title;
      btn.textContent = label;
      Object.entries(attrs).forEach(([k, v]) => {
        if (v === null || v === undefined) return;
        btn.dataset[k] = String(v);
      });
      if (disabled) btn.disabled = true;
      return btn;
    };
    items.forEach((item) => {
      const li = document.createElement('li');
      li.className = 'ref-item';
      li.dataset.refType = type;
      li.dataset.refId = String(item.id);

      const row = document.createElement('div');
      row.className = 'ref-row';
      const main = document.createElement('div');
      main.className = 'ref-main';
      const handle = document.createElement('span');
      handle.className = 'drag-handle';
      handle.title = '드래그하여 순서 변경';
      handle.setAttribute('aria-label', '순서 이동 핸들');
      const dot = document.createElement('span');
      dot.className = 'dot-grid';
      dot.setAttribute('aria-hidden', 'true');
      dot.append(document.createElement('i'), document.createElement('i'), document.createElement('i'), document.createElement('i'));
      handle.append(dot);
      const name = document.createElement('span');
      name.className = 'ref-name';
      name.textContent = String(item.name || '');
      main.append(handle, name);

      if (type === 'license-statuses') {
        const toneWrap = document.createElement('span');
        toneWrap.className = 'license-tone-wrap';
        const select = document.createElement('select');
        select.className = 'license-tone-select';
        select.dataset.refType = type;
        select.dataset.refId = String(item.id);
        select.dataset.action = 'tone-select';
        Object.keys(licenseToneLabelMap).forEach((tone) => {
          const option = document.createElement('option');
          option.value = tone;
          option.textContent = licenseToneLabelMap[tone];
          if (item.badge_tone === tone) option.selected = true;
          select.append(option);
        });
        const toneBtn = makeActionBtn('색상저장', '톤 저장', { refType: type, refId: item.id, action: 'tone-save' });
        toneWrap.append(select, toneBtn);
        main.append(toneWrap);
      } else if (type === 'asset-statuses') {
        const metaWrap = document.createElement('span');
        metaWrap.className = 'ref-meta-controls';
        metaWrap.append(
          createMetaSelect({
            options: assetStatusSystemKeyOptions,
            selectedValue: item.system_key,
            placeholder: '상태 의미(자동)',
            action: 'system-key-select',
            refType: type,
            refId: item.id,
          }),
          createMetaSelect({
            options: toneOptions,
            selectedValue: item.badge_tone,
            placeholder: '색상 자동',
            action: 'badge-tone-select',
            refType: type,
            refId: item.id,
          }),
          makeActionBtn('메타저장', '상태 의미/색상 저장', { refType: type, refId: item.id, action: 'metadata-save' })
        );
        main.append(metaWrap);
      } else if (type === 'stock-types') {
        const metaWrap = document.createElement('span');
        metaWrap.className = 'ref-meta-controls';
        metaWrap.append(
          createMetaSelect({
            options: stockTypeSystemKeyOptions,
            selectedValue: item.system_key,
            placeholder: '재고 의미(자동)',
            action: 'system-key-select',
            refType: type,
            refId: item.id,
          }),
          makeActionBtn('의미저장', '재고 형태 의미 저장', { refType: type, refId: item.id, action: 'metadata-save' })
        );
        main.append(metaWrap);
      }

      const usage = document.createElement('span');
      usage.className = 'usage-badge';
      usage.textContent = `사용 ${item.usage_count ?? 0}`;
      main.append(usage);

      const actions = document.createElement('div');
      actions.className = 'ref-actions';
      actions.append(
        makeActionBtn('✏️', '이름 수정', { refType: type, refId: item.id, action: 'edit' }),
        makeActionBtn('⤴', '위로', { refType: type, refId: item.id, direction: 'up' }),
        makeActionBtn('⤵', '아래로', { refType: type, refId: item.id, direction: 'down' }),
        makeActionBtn(
          '🗑',
          (item.usage_count ?? 0) === 0 ? '삭제' : '사용중이라 삭제 불가',
          { refType: type, refId: item.id, action: 'delete' },
          (item.usage_count ?? 0) === 0 ? 'danger' : 'ghost',
          (item.usage_count ?? 0) !== 0
        )
      );

      row.append(main, actions);
      li.append(row);
      el.append(li);
    });
  };

  const persistOrder = async (listEl, type) => {
    const ids = Array.from(listEl.querySelectorAll('.ref-item')).map((el) => Number(el.dataset.refId));
    if (isCustomItemType(type)) {
      const tabId = customTabIdFromType(type);
      if (!tabId) return;
      await api(`/api/v1/custom-reference-tabs/${tabId}/items/reorder`, { method: 'POST', body: JSON.stringify({ ids }) });
      return;
    }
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
    const preferredTab = tabMenu?.querySelector('.tab-btn.active')?.dataset.tab || null;
    try {
      const [categories, vendors, locations, workGroups, stockTypes, assetTypes, assetStatuses, licenseStatuses, renewalCycles, customTabRows] = await Promise.all([
        api('/api/v1/categories'),
        api('/api/v1/vendors'),
        api('/api/v1/locations'),
        api('/api/v1/work-groups'),
        api('/api/v1/stock-types'),
        api('/api/v1/asset-types'),
        api('/api/v1/asset-statuses'),
        api('/api/v1/license-statuses'),
        api('/api/v1/renewal-cycles'),
        api('/api/v1/custom-reference-tabs'),
      ]);
      customTabs = customTabRows || [];
      renderCustomTabPanels(preferredTab);
      renderReferenceList(categoryList, categories, 'categories');
      renderReferenceList(vendorList, vendors, 'vendors');
      renderReferenceList(locationList, locations, 'locations');
      renderReferenceList(workGroupList, workGroups, 'work-groups');
      renderReferenceList(stockTypeList, stockTypes, 'stock-types');
      renderReferenceList(assetTypeList, assetTypes, 'asset-types');
      renderReferenceList(assetStatusList, assetStatuses, 'asset-statuses');
      renderReferenceList(licenseStatusList, licenseStatuses, 'license-statuses');
      renderReferenceList(renewalCycleList, renewalCycles, 'renewal-cycles');
      const customItemResults = await Promise.all(
        customTabs.map((tab) =>
          api(`/api/v1/custom-reference-tabs/${tab.id}/items`).then((items) => ({ tab, items }))
        )
      );
      customItemResults.forEach(({ tab, items }) => {
        const listEl = document.getElementById(`refCustomList-${tab.id}`);
        renderReferenceList(listEl, items, `custom-items:${tab.id}`);
        bindDragSort(listEl, `custom-items:${tab.id}`);
      });
      const counts = {
        category: categories.length,
        vendor: vendors.length,
        location: locations.length,
        'work-group': workGroups.length,
        'stock-type': stockTypes.length,
        'asset-type': assetTypes.length,
        'asset-status': assetStatuses.length,
        'license-status': licenseStatuses.length,
        'renewal-cycle': renewalCycles.length,
      };
      customItemResults.forEach(({ tab, items }) => {
        counts[tab.key] = items.length;
      });
      updateTabCounts(counts);
      normalizeActiveTab(preferredTab);
    } catch (e) {
      showToast(e.message, true);
    }
  };

  bindSimpleForm('categoryForm', '/api/v1/categories', (fd) => ({ name: fd.get('name'), description: null }), refreshRefs);
  bindSimpleForm('vendorForm', '/api/v1/vendors', (fd) => ({ name: fd.get('name'), support_email: null, support_phone: null }), refreshRefs);
  bindSimpleForm('locationForm', '/api/v1/locations', (fd) => ({ name: fd.get('name'), address: null }), refreshRefs);
  bindSimpleForm('workGroupForm', '/api/v1/work-groups', (fd) => ({ name: fd.get('name'), description: null }), refreshRefs);
  bindSimpleForm(
    'stockTypeForm',
    '/api/v1/stock-types',
    (fd) => {
      const payload = { name: fd.get('name'), description: null };
      const systemKey = String(fd.get('system_key') || '').trim();
      if (systemKey) payload.system_key = systemKey;
      return payload;
    },
    refreshRefs
  );
  bindSimpleForm('assetTypeForm', '/api/v1/asset-types', (fd) => ({ name: fd.get('name'), description: null }), refreshRefs);
  bindSimpleForm(
    'assetStatusForm',
    '/api/v1/asset-statuses',
    (fd) => {
      const payload = { name: fd.get('name'), description: null };
      const systemKey = String(fd.get('system_key') || '').trim();
      const badgeTone = String(fd.get('badge_tone') || '').trim();
      if (systemKey) payload.system_key = systemKey;
      if (badgeTone) payload.badge_tone = badgeTone;
      return payload;
    },
    refreshRefs
  );
  bindSimpleForm(
    'licenseStatusForm',
    '/api/v1/license-statuses',
    (fd) => ({ name: fd.get('name'), description: null, badge_tone: fd.get('badge_tone') || 'info' }),
    refreshRefs
  );
  bindSimpleForm('renewalCycleForm', '/api/v1/renewal-cycles', (fd) => ({ name: fd.get('name'), description: null }), refreshRefs);

  document.addEventListener('submit', async (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    if (!form.classList.contains('custom-item-form')) return;
    event.preventDefault();
    const tabId = Number(form.dataset.customTabId);
    if (!tabId) return;
    const fd = new FormData(form);
    const name = String(fd.get('name') || '').trim();
    if (!name) return showToast('항목명을 입력하세요.', true);
    try {
      await api(`/api/v1/custom-reference-tabs/${tabId}/items`, {
        method: 'POST',
        body: JSON.stringify({ name, description: null }),
      });
      form.reset();
      await refreshRefs();
      showToast('저장되었습니다');
    } catch (e) {
      showToast(e.message, true);
    }
  });

  const onMove = async (event) => {
    const rawTarget = event.target;
    if (!(rawTarget instanceof Element)) return;
    const target = rawTarget.closest('button');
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
      } else if (action === 'tone-save') {
        const select = target
          .closest('.ref-item')
          ?.querySelector('select[data-action="tone-select"]');
        const badgeTone = select instanceof HTMLSelectElement ? select.value : '';
        if (!badgeTone) return showToast('톤을 선택하세요.', true);
        await api(`/api/v1/${type}/${id}/style`, { method: 'PATCH', body: JSON.stringify({ badge_tone: badgeTone }) });
      } else if (action === 'metadata-save') {
        const row = target.closest('.ref-item');
        const systemKeySelect = row?.querySelector('select[data-action="system-key-select"]');
        const badgeToneSelect = row?.querySelector('select[data-action="badge-tone-select"]');
        const payload = {};
        if (systemKeySelect instanceof HTMLSelectElement) payload.system_key = systemKeySelect.value || null;
        if (badgeToneSelect instanceof HTMLSelectElement) payload.badge_tone = badgeToneSelect.value || null;
        await api(`/api/v1/${type}/${id}`, { method: 'PATCH', body: JSON.stringify(payload) });
      } else if (action === 'delete') {
        if (isCustomItemType(type)) {
          const tabId = customTabIdFromType(type);
          if (!tabId) return;
          await api(`/api/v1/custom-reference-tabs/${tabId}/items/${id}`, { method: 'DELETE' });
        } else {
          await api(`/api/v1/${type}/${id}`, { method: 'DELETE' });
        }
      } else if (direction) {
        if (isCustomItemType(type)) {
          const tabId = customTabIdFromType(type);
          if (!tabId) return;
          await api(`/api/v1/custom-reference-tabs/${tabId}/items/${id}/move?direction=${direction}`, { method: 'POST' });
        } else {
          await api(`/api/v1/${type}/${id}/move?direction=${direction}`, { method: 'POST' });
        }
      }
      await refreshRefs();
    } catch (e) {
      showToast(e.message, true);
    }
  };

  referenceCard?.addEventListener('click', onMove);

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
      if (isCustomItemType(editState.type)) {
        const tabId = customTabIdFromType(editState.type);
        if (!tabId) return;
        await api(`/api/v1/custom-reference-tabs/${tabId}/items/${editState.id}`, {
          method: 'PATCH',
          body: JSON.stringify({ name: nextName }),
        });
      } else {
        await api(`/api/v1/${editState.type}/${editState.id}`, { method: 'PATCH', body: JSON.stringify({ name: nextName }) });
      }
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
  bindDragSort(workGroupList, 'work-groups');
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
    normalizeActiveTab(tab);
  });

  refreshTabLabels().then(() => {
    refreshRefs();
  });
}

function initReferenceGroupsPage() {
  const groupForm = document.getElementById('groupForm');
  const groupsCard = groupForm?.closest('.card') || null;
  const groupList = document.getElementById('groupList');
  let groupEditModal = document.getElementById('groupEditModal');
  let groupEditForm = document.getElementById('groupEditForm');
  let groupEditName = document.getElementById('groupEditName');
  let groupEditCancelBtn = document.getElementById('groupEditCancelBtn');
  const groupConfirmModal = document.getElementById('groupConfirmModal');
  const groupConfirmMessage = document.getElementById('groupConfirmMessage');
  const groupConfirmCancelBtn = document.getElementById('groupConfirmCancelBtn');
  const groupConfirmOkBtn = document.getElementById('groupConfirmOkBtn');
  const editState = { kind: null, key: null, id: null };
  const confirmState = { resolver: null };
  if (!groupForm || !groupList || !groupConfirmModal || !groupConfirmMessage || !groupConfirmCancelBtn || !groupConfirmOkBtn) return;

  if (!groupEditModal || !groupEditForm || !groupEditName) {
    const wrap = document.createElement('div');
    wrap.innerHTML = `
      <div id="groupEditModal" class="modal hidden" role="dialog" aria-modal="true" aria-labelledby="groupEditTitle">
        <div class="modal-backdrop" data-close-group-edit="1"></div>
        <div class="modal-dialog">
          <h3 id="groupEditTitle">그룹 이름 수정</h3>
          <form id="groupEditForm" class="modal-form">
            <input id="groupEditName" name="name" placeholder="새 그룹명" required />
            <div class="modal-actions">
              <button type="button" class="ghost" id="groupEditCancelBtn">취소</button>
              <button type="submit">저장</button>
            </div>
          </form>
        </div>
      </div>
    `;
    document.body.appendChild(wrap.firstElementChild);
    groupEditModal = document.getElementById('groupEditModal');
    groupEditForm = document.getElementById('groupEditForm');
    groupEditName = document.getElementById('groupEditName');
    groupEditCancelBtn = document.getElementById('groupEditCancelBtn');
  }

  let defaultTabOrder = [
    'asset-type',
    'asset-status',
    'license-status',
    'renewal-cycle',
    'category',
    'vendor',
    'location',
    'work-group',
    'stock-type',
  ];
  const defaultTabBaseLabel = {
    'asset-type': '자산 유형',
    'asset-status': '상태',
    'license-status': '라이선스 상태',
    'renewal-cycle': '갱신주기',
    category: '카테고리',
    vendor: '벤더',
    location: '위치',
    'work-group': '업무그룹',
    'stock-type': '재고 형태',
  };

  const renderGroupRows = (rows) => {
    groupList.innerHTML = rows
      .map((row) => {
        const safeName = escapeHtml(row.name || '');
        const kind = row.kind === 'default' ? 'default' : 'custom';
        const orderToken = kind === 'default' ? `default:${row.key}` : `custom:${row.id}`;
        const itemCount = Number(row.item_count || 0);
        return `
        <li class="ref-item" data-group-kind="${kind}" data-default-key="${row.key || ''}" data-group-id="${row.id || ''}" data-item-count="${itemCount}" data-order-token="${orderToken}">
          <div class="ref-row">
            <div class="ref-main">
              <span class="drag-handle" title="드래그하여 순서 변경" aria-label="순서 이동 핸들">
                <span class="dot-grid" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
              </span>
              <span class="ref-name">${safeName}</span>
              <span class="usage-badge">기준정보 ${itemCount}</span>
            </div>
            <div class="ref-actions">
              <button class="ghost" data-action="edit" data-kind="${kind}" data-id="${row.id || ''}" data-key="${row.key || ''}" data-name="${safeName}">✏️</button>
              <button class="ghost" data-action="up">⤴</button>
              <button class="ghost" data-action="down">⤵</button>
              <button class="danger" title="삭제" data-action="delete" data-kind="${kind}" data-id="${row.id || ''}" data-key="${row.key || ''}">🗑</button>
            </div>
          </div>
        </li>
      `;
      })
      .join('');
  };

  const persistGroupOrder = async () => {
    const order = Array.from(groupList.querySelectorAll('.ref-item'))
      .map((el) => String(el.dataset.orderToken || '').trim())
      .filter(Boolean);
    if (order.length === 0) return;
    await api('/api/v1/reference-groups/order', {
      method: 'PATCH',
      body: JSON.stringify({ order }),
    });
  };

  const bindGroupDragSort = () => {
    let draggingEl = null;
    let dirtyOrder = false;
    let moveHandler = null;
    let upHandler = null;

    const clearDropMarks = () => {
      groupList.querySelectorAll('.ref-item.drop-before, .ref-item.drop-after').forEach((item) => {
        item.classList.remove('drop-before', 'drop-after');
      });
    };

    groupList.addEventListener('mousedown', (event) => {
      const target = event.target;
      if (!(target instanceof Element)) return;
      const handle = target.closest('.drag-handle');
      if (!handle) return;
      const item = handle.closest('.ref-item');
      if (!item || !groupList.contains(item)) return;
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
        if (!overItem || overItem === draggingEl || !groupList.contains(overItem)) return;
        const rect = overItem.getBoundingClientRect();
        const before = moveEvent.clientY < rect.top + rect.height / 2;
        clearDropMarks();
        overItem.classList.add(before ? 'drop-before' : 'drop-after');
        const next = before ? overItem : overItem.nextSibling;
        if (next !== draggingEl) {
          groupList.insertBefore(draggingEl, next);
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
          await persistGroupOrder();
          showToast('그룹 순서가 저장되었습니다');
          await refresh();
        } catch (e) {
          showToast(e.message, true);
          await refresh();
        } finally {
          dirtyOrder = false;
        }
      };

      document.addEventListener('mousemove', moveHandler);
      document.addEventListener('mouseup', upHandler);
    });
  };

  const openEditModal = (name, payload) => {
    editState.kind = payload.kind;
    editState.key = payload.key || null;
    editState.id = payload.id || null;
    groupEditName.value = name || '';
    groupEditModal.classList.remove('hidden');
    groupEditName.focus();
    groupEditName.select();
  };

  const closeEditModal = () => {
    groupEditModal.classList.add('hidden');
    editState.kind = null;
    editState.key = null;
    editState.id = null;
    groupEditForm.reset();
  };

  const closeConfirmModal = (confirmed) => {
    groupConfirmModal.classList.add('hidden');
    const resolver = confirmState.resolver;
    confirmState.resolver = null;
    if (typeof resolver === 'function') resolver(Boolean(confirmed));
  };

  const confirmWithModal = (message) =>
    new Promise((resolve) => {
      confirmState.resolver = resolve;
      groupConfirmMessage.textContent = message;
      groupConfirmModal.classList.remove('hidden');
      groupConfirmOkBtn.focus();
    });

  const refresh = async () => {
    try {
      const [
        labelsResp,
        orderResp,
        groupOrderResp,
        rows,
        categories,
        vendors,
        locations,
        workGroups,
        stockTypes,
        assetTypes,
        assetStatuses,
        licenseStatuses,
        renewalCycles,
      ] = await Promise.all([
        api('/api/v1/reference-tabs/labels'),
        api('/api/v1/reference-tabs/order'),
        api('/api/v1/reference-groups/order'),
        api('/api/v1/custom-reference-tabs'),
        api('/api/v1/categories'),
        api('/api/v1/vendors'),
        api('/api/v1/locations'),
        api('/api/v1/work-groups'),
        api('/api/v1/stock-types'),
        api('/api/v1/asset-types'),
        api('/api/v1/asset-statuses'),
        api('/api/v1/license-statuses'),
        api('/api/v1/renewal-cycles'),
      ]);
      if (Array.isArray(orderResp?.order) && orderResp.order.length > 0) defaultTabOrder = orderResp.order;
      const labels = labelsResp?.labels || {};
      const counts = {
        'asset-type': assetTypes.length,
        'asset-status': assetStatuses.length,
        'license-status': licenseStatuses.length,
        'renewal-cycle': renewalCycles.length,
        category: categories.length,
        vendor: vendors.length,
        location: locations.length,
        'work-group': workGroups.length,
        'stock-type': stockTypes.length,
      };
      const defaultRows = defaultTabOrder.map((key) => ({
        kind: 'default',
        key,
        name: labels[key] || defaultTabBaseLabel[key] || key,
        item_count: Number(counts[key] || 0),
      }));
      const customRows = (rows || []).map((row) => ({
        kind: 'custom',
        id: row.id,
        name: row.name,
        item_count: Number(row.item_count || 0),
      }));
      const rowByToken = new Map();
      defaultRows.forEach((row) => rowByToken.set(`default:${row.key}`, row));
      customRows.forEach((row) => rowByToken.set(`custom:${row.id}`, row));
      const fallbackTokens = [...defaultRows.map((row) => `default:${row.key}`), ...customRows.map((row) => `custom:${row.id}`)];
      const incomingTokens = Array.isArray(groupOrderResp?.order) ? groupOrderResp.order.map((token) => String(token)) : [];
      const orderedTokens = [];
      incomingTokens.forEach((token) => {
        if (rowByToken.has(token) && !orderedTokens.includes(token)) orderedTokens.push(token);
      });
      fallbackTokens.forEach((token) => {
        if (!orderedTokens.includes(token)) orderedTokens.push(token);
      });
      renderGroupRows(orderedTokens.map((token) => rowByToken.get(token)).filter(Boolean));
    } catch (e) {
      showToast(e.message, true);
    }
  };

  groupForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    groupForm.dataset.forceSubmit = '1';
  });

  const createGroup = async () => {
    try {
      const fd = new FormData(groupForm);
      const name = String(fd.get('name') || '').trim();
      if (!name) return showToast('그룹명을 입력하세요.', true);
      await api('/api/v1/custom-reference-tabs', { method: 'POST', body: JSON.stringify({ name }) });
      groupForm.reset();
      await refresh();
      showToast('그룹이 생성되었습니다');
    } catch (e) {
      const msg = String(e.message || '그룹 생성에 실패했습니다.');
      showToast(msg, true);
      await openAlertModal(msg, '그룹 생성 실패');
    }
  };

  groupForm.addEventListener('submit', async (event) => {
    if (groupForm.dataset.forceSubmit !== '1') return;
    event.preventDefault();
    groupForm.dataset.forceSubmit = '0';
    await createGroup();
  });
  const groupSubmitBtn = groupForm.querySelector('button[type="submit"], button:not([type])');
  groupSubmitBtn?.addEventListener('click', async (event) => {
    event.preventDefault();
    await createGroup();
  });

  groupsCard?.addEventListener('click', async (event) => {
    const rawTarget = event.target;
    if (!(rawTarget instanceof Element)) return;
    const button = rawTarget.closest('button');
    if (!(button instanceof HTMLButtonElement)) return;
    event.preventDefault();
    const action = button.dataset.action;
    if (!action) return;
    try {
      if (action === 'edit') {
        const kind = button.dataset.kind;
        const prev = button.closest('.ref-item')?.querySelector('.ref-name')?.textContent?.trim() || button.dataset.name || '';
        if (kind === 'default') {
          const key = button.dataset.key;
          if (!key) return;
          openEditModal(prev, { kind: 'default', key });
        } else {
          const id = Number(button.dataset.id);
          if (!id) return;
          openEditModal(prev, { kind: 'custom', id });
        }
      } else if (action === 'delete') {
        const kind = button.dataset.kind;
        if (kind === 'default') {
          const key = button.dataset.key;
          if (!key) return;
          await api(`/api/v1/reference-tabs/${key}`, { method: 'DELETE' });
          showToast('그룹이 삭제되었습니다');
          await refresh();
          return;
        }
        const id = Number(button.dataset.id);
        if (!id) return;
        const itemCount = Number(button.closest('.ref-item')?.dataset.itemCount || 0);
        if (itemCount > 0) {
          await openAlertModal(`기준정보 ${itemCount}개가 있어 삭제할 수 없습니다.\n기준정보가 없어야 삭제할 수 있습니다.`, '삭제 불가');
          return;
        }
        const confirmed = await confirmWithModal('그룹과 그룹 내 항목이 모두 삭제됩니다. 계속할까요?');
        if (!confirmed) return;
        await api(`/api/v1/custom-reference-tabs/${id}`, { method: 'DELETE' });
        showToast('그룹이 삭제되었습니다');
      } else if (action === 'up' || action === 'down') {
        const item = button.closest('.ref-item');
        if (!item) return;
        const sibling = action === 'up' ? item.previousElementSibling : item.nextElementSibling;
        if (!sibling) return;
        if (action === 'up') {
          groupList.insertBefore(item, sibling);
        } else {
          groupList.insertBefore(sibling, item);
        }
        await persistGroupOrder();
        showToast('그룹 순서가 저장되었습니다');
      }
      await refresh();
    } catch (e) {
      if (action === 'delete' && String(e.message || '').includes('삭제할 수 없습니다')) {
        await openAlertModal(String(e.message), '삭제 불가');
      }
      showToast(e.message, true);
    }
  });

  groupEditModal.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closeGroupEdit === '1') closeEditModal();
  });
  groupConfirmModal.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closeGroupConfirm === '1') closeConfirmModal(false);
  });
  groupEditCancelBtn?.addEventListener('click', closeEditModal);
  groupConfirmCancelBtn?.addEventListener('click', () => closeConfirmModal(false));
  groupConfirmOkBtn?.addEventListener('click', () => closeConfirmModal(true));
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !groupEditModal.classList.contains('hidden')) closeEditModal();
    if (event.key === 'Escape' && !groupConfirmModal.classList.contains('hidden')) closeConfirmModal(false);
  });
  groupEditForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const next = groupEditName.value.trim();
    if (!next) return showToast('그룹명을 입력하세요.', true);
    try {
      if (editState.kind === 'default' && editState.key) {
        await api(`/api/v1/reference-tabs/labels/${editState.key}`, { method: 'PATCH', body: JSON.stringify({ label: next }) });
        showToast('그룹명이 수정되었습니다');
      } else if (editState.kind === 'custom' && editState.id) {
        await api(`/api/v1/custom-reference-tabs/${editState.id}`, { method: 'PATCH', body: JSON.stringify({ name: next }) });
        showToast('그룹명이 수정되었습니다');
      } else {
        return;
      }
      closeEditModal();
      await refresh();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  bindGroupDragSort();
  refresh();
}
