if (!window.ITAMCommon) {
  throw new Error('console.common.js is required before console.assets.js');
}

const { getAssetStatusBadgeClass } = window.ITAMCommon;

function initAssetCreatePage() {
  const form = document.getElementById('assetForm');
  if (!form) return;
  const dynamicFieldSections = document.getElementById('assetDynamicFieldSections');
  const createRefLabelDefaults = {
    'asset-type': '자산유형',
    'asset-status': '자산상태',
    category: '자산분류',
    vendor: '벤더',
    location: '위치',
    'work-group': '업무그룹',
    'stock-type': '수량기준',
    'renewal-cycle': '임차',
  };
  const createSectionLabelDefaults = {
    basic: '기본 식별 정보',
    classification: '분류/기준정보',
    network: '운영/네트워크 정보',
    contract: '계약/상태 정보',
    misc: '추가 정보',
    general: '추가 정보',
  };
  const createCustomReferenceAliases = {
    category_class: ['자산분류', '카테고리'],
    lease_type: ['임차', '갱신주기'],
    internet_contact: ['인터넷접점 대상여부', '인터넷접점대상여부', '인터넷접점'],
    asset_ownership: ['자산소유'],
    ownership: ['자산소유권', '소유권', '벤더'],
    quantity_basis: ['수량기준', '재고형태', '재고 형태'],
  };
  const supplementalNoteFields = [
    ['고정자산번호', 'fixed_asset_number'],
    ['번호', 'line_no'],
    ['자산소유', 'asset_ownership'],
    ['HOSTNAME', 'hostname'],
    ['운영IP', 'operating_ip'],
    ['기타IP', 'other_ip'],
    ['수량', 'quantity'],
    ['공제회담당', 'union_manager'],
    ['유지관리담당', 'maintenance_manager'],
    ['유지보수상태', 'maintenance_status'],
    ['상세위치', 'location_detail'],
    ['RACK', 'rack'],
    ['제작사', 'manufacturer'],
    ['도입사업명', 'project_name'],
    ['모/자 구분', 'parent_child_type'],
    ['OS', 'os_name'],
    ['SW Version', 'sw_version'],
    ['CPU Model', 'cpu_model'],
    ['CPU코어', 'cpu_core'],
    ['메모리(최대)', 'memory_max'],
    ['메모리(사용)', 'memory_used'],
    ['메모리(최대뱅크)', 'memory_bank_max'],
    ['메모리(사용뱅크)', 'memory_bank_used'],
    ['디스크(최대)', 'disk_max'],
    ['디스크(사용)', 'disk_used'],
    ['NIC1IP', 'nic1_ip'],
    ['VIP1', 'vip1'],
    ['MACHINE TYPE', 'machine_type'],
    ['비고', 'remark'],
    ['담당엔지니어', 'engineer'],
    ['유지관리업체', 'maintenance_company'],
    ['사용용도', 'usage_purpose'],
  ];
  const structuredMetaKeys = new Set([
    ...supplementalNoteFields.map(([label]) => label),
    '인터넷접점대상여부',
    '자산소유권',
    '자산분류',
    '수량기준',
    '임차',
    '메모',
  ]);
  const staticFieldNameByFieldKey = {
    asset_tag: 'asset_tag',
    fixed_asset_number: 'fixed_asset_number',
    name: 'name',
    asset_type: 'asset_type',
    status: 'status',
    category_id: 'category_id',
    vendor_id: 'vendor_id',
    location_id: 'location_id',
    work_group_id: 'work_group_id',
    stock_type_id: 'stock_type_id',
    asset_ownership: 'asset_ownership',
    ownership_name: 'ownership_ref',
    hostname: 'hostname',
    operating_ip: 'operating_ip',
    other_ip: 'other_ip',
    manufacturer: 'manufacturer',
    maintenance_company: 'maintenance_company',
    serial_number: 'serial_number',
    model_number: 'model_number',
    license_plan: 'sw_version',
    purchase_date: 'purchase_date',
    purchase_cost: 'purchase_cost',
    warranty_expiry: 'warranty_expiry',
    contract_start_date: 'contract_start_date',
    contract_end_date: 'contract_end_date',
    renewal_cycle: 'renewal_cycle',
    notes: 'notes_input',
  };

  const internetContactSelect = document.getElementById('internetContactSelect');
  const assetOwnershipSelect = document.getElementById('assetOwnership');
  const categorySelect = document.getElementById('categorySelect');
  const assetTypeSelect = document.getElementById('assetTypeSelect');
  const assetStatusSelect = document.getElementById('assetStatus');
  const ownershipRefSelect = document.getElementById('ownershipRefSelect');
  const vendorSelect = document.getElementById('vendorSelect');
  const stockTypeSelect = document.getElementById('stockTypeSelect');
  const locationSelect = document.getElementById('locationSelect');
  const workGroupSelect = document.getElementById('workGroupSelect');
  const renewalCycleSelect = document.getElementById('renewalCycleSelect');
  let createContext = { field_layout: [], reference_catalog: { custom_tabs: [] } };

  const fillSelectWithRows = (selectEl, defaultLabel, rows, valueGetter = (row) => row?.id, labelGetter = (row) => row?.name) => {
    if (!selectEl) return;
    const previousValue = selectEl.value;
    selectEl.replaceChildren();
    const defaultOption = document.createElement('option');
    defaultOption.value = '';
    defaultOption.textContent = defaultLabel;
    selectEl.append(defaultOption);
    for (const row of rows || []) {
      const option = document.createElement('option');
      option.value = String(valueGetter(row) ?? '');
      option.textContent = String(labelGetter(row) ?? '');
      selectEl.append(option);
    }
    if (previousValue && Array.from(selectEl.options).some((option) => option.value === previousValue)) {
      selectEl.value = previousValue;
    }
  };

  const resolveCustomReferenceItemsFromCatalog = (catalog, nameMap) => {
    const tabs = Array.isArray(catalog?.custom_tabs) ? catalog.custom_tabs : [];
    const tabByNormalized = new Map(tabs.map((tab) => [normalizeTabName(tab.name), tab]));
    const resolveTab = (rawNames) => {
      const aliases = (Array.isArray(rawNames) ? rawNames : [rawNames]).map((name) => normalizeTabName(name)).filter(Boolean);
      if (aliases.length === 0) return null;
      for (const alias of aliases) {
        const exact = tabByNormalized.get(alias);
        if (exact) return exact;
      }
      return tabs.find((tab) => {
        const normalizedTab = normalizeTabName(tab.name);
        return aliases.some((alias) => normalizedTab.includes(alias) || alias.includes(normalizedTab));
      }) || null;
    };
    const result = {};
    Object.entries(nameMap).forEach(([key, names]) => {
      const tab = resolveTab(names);
      if (!tab) return;
      result[key] = { tab, items: Array.isArray(tab.items) ? tab.items : [] };
    });
    return result;
  };

  const resolveReferenceRowsForField = (fieldDefinition, referenceCatalog) => {
    if (!fieldDefinition) return [];
    const source = String(fieldDefinition.options_source || '').trim();
    if (!source || source === 'none') return [];
    const simpleSourceMap = {
      categories: referenceCatalog.categories || [],
      vendors: referenceCatalog.vendors || [],
      locations: referenceCatalog.locations || [],
      work_groups: referenceCatalog.work_groups || [],
      stock_types: referenceCatalog.stock_types || [],
      asset_types: referenceCatalog.asset_types || [],
      asset_statuses: referenceCatalog.asset_statuses || [],
      renewal_cycles: referenceCatalog.renewal_cycles || [],
    };
    if (simpleSourceMap[source]) return simpleSourceMap[source];
    if (source !== 'custom_reference_items') return [];
    const matched = resolveCustomReferenceItemsFromCatalog(referenceCatalog, {
      target: [fieldDefinition.options_source_key || fieldDefinition.label || fieldDefinition.field_key],
    });
    return matched.target?.items || [];
  };

  const sectionLabelForField = (sectionKey) => {
    const normalized = String(sectionKey || '').trim();
    if (!normalized) return createSectionLabelDefaults.general;
    return (
      createSectionLabelDefaults[normalized] ||
      normalized
        .split(/[_-]/)
        .filter(Boolean)
        .map((chunk) => chunk.charAt(0).toUpperCase() + chunk.slice(1))
        .join(' ')
    );
  };

  const updateFieldPresentation = (fieldDefinition) => {
    const fieldName = staticFieldNameByFieldKey[fieldDefinition.field_key];
    if (!fieldName) return;
    const fieldEl = form.elements.namedItem(fieldName);
    if (!(fieldEl instanceof HTMLElement)) return;
    const labelEl = fieldEl.closest('.field-with-label')?.querySelector('.field-label');
    if (labelEl instanceof HTMLElement) {
      const suffix = fieldDefinition.options_source && fieldDefinition.options_source !== 'none' ? ' (기준정보)' : '';
      labelEl.textContent = `${fieldDefinition.label}${suffix}`;
    }
    if ('required' in fieldEl) fieldEl.required = Boolean(fieldDefinition.is_required);
    if ((fieldEl instanceof HTMLInputElement || fieldEl instanceof HTMLTextAreaElement) && !fieldEl.placeholder) {
      fieldEl.placeholder = fieldDefinition.label;
    }
  };

  const renderDynamicFieldSections = (fieldLayout, referenceCatalog) => {
    if (!dynamicFieldSections) return;
    const previousValues = Object.fromEntries(
      Array.from(dynamicFieldSections.querySelectorAll('[data-dynamic-asset-field="1"]')).map((el) => [
        el.getAttribute('data-meta-key') || '',
        el instanceof HTMLInputElement || el instanceof HTMLSelectElement || el instanceof HTMLTextAreaElement ? el.value : '',
      ])
    );
    dynamicFieldSections.replaceChildren();
    const extraFields = (fieldLayout || []).filter((fieldDefinition) => {
      if (fieldDefinition.storage_kind !== 'meta' || !fieldDefinition.is_active) return false;
      if (staticFieldNameByFieldKey[fieldDefinition.field_key]) return false;
      const metaKey = String(fieldDefinition.meta_key || fieldDefinition.field_key || '').trim();
      return metaKey && !structuredMetaKeys.has(metaKey);
    });
    if (extraFields.length === 0) return;

    const groupedFields = new Map();
    extraFields.forEach((fieldDefinition) => {
      const sectionKey = String(fieldDefinition.section_key || 'general').trim() || 'general';
      if (!groupedFields.has(sectionKey)) groupedFields.set(sectionKey, []);
      groupedFields.get(sectionKey).push(fieldDefinition);
    });

    const introTitle = document.createElement('div');
    introTitle.className = 'form-section-title';
    introTitle.textContent = '추가 정의 필드';
    dynamicFieldSections.append(introTitle);

    groupedFields.forEach((rows, sectionKey) => {
      const sectionTitle = document.createElement('div');
      sectionTitle.className = 'form-section-title';
      sectionTitle.textContent = sectionLabelForField(sectionKey);
      dynamicFieldSections.append(sectionTitle);

      rows.forEach((fieldDefinition) => {
        const metaKey = String(fieldDefinition.meta_key || fieldDefinition.field_key || '').trim();
        if (!metaKey) return;
        const wrapper = document.createElement('div');
        wrapper.className = 'field-with-label';
        const labelEl = document.createElement('label');
        labelEl.className = 'field-label';
        labelEl.textContent = fieldDefinition.label;
        const fieldId = `assetDynamicField-${fieldDefinition.id}`;
        labelEl.htmlFor = fieldId;

        const optionRows = resolveReferenceRowsForField(fieldDefinition, referenceCatalog);
        let inputEl;
        if (fieldDefinition.input_type === 'textarea' || fieldDefinition.data_type === 'multiline') {
          inputEl = document.createElement('textarea');
        } else if (fieldDefinition.input_type === 'select') {
          inputEl = document.createElement('select');
          const defaultOption = document.createElement('option');
          defaultOption.value = '';
          defaultOption.textContent = fieldDefinition.label;
          inputEl.append(defaultOption);
          optionRows.forEach((row) => {
            const option = document.createElement('option');
            option.value = String(row?.name || '');
            option.textContent = String(row?.name || '');
            inputEl.append(option);
          });
          if (optionRows.length === 0 && fieldDefinition.options_source !== 'none') {
            inputEl.title = '연결된 기준정보 값이 아직 없습니다.';
          }
        } else {
          inputEl = document.createElement('input');
          inputEl.type = fieldDefinition.input_type === 'date' ? 'date' : fieldDefinition.input_type === 'number' ? 'number' : 'text';
        }
        inputEl.id = fieldId;
        inputEl.setAttribute('data-dynamic-asset-field', '1');
        inputEl.setAttribute('data-meta-key', metaKey);
        inputEl.setAttribute('data-field-label', fieldDefinition.label);
        inputEl.required = Boolean(fieldDefinition.is_required);
        if (inputEl instanceof HTMLInputElement || inputEl instanceof HTMLTextAreaElement) {
          inputEl.placeholder = fieldDefinition.label;
        }
        if (Object.prototype.hasOwnProperty.call(previousValues, metaKey)) {
          inputEl.value = previousValues[metaKey];
        }
        wrapper.append(labelEl, inputEl);
        dynamicFieldSections.append(wrapper);
      });
    });
  };

  const applyCreateContext = (context) => {
    createContext = context || { field_layout: [], reference_catalog: { custom_tabs: [] } };
    const fieldLayout = Array.isArray(createContext.field_layout) ? createContext.field_layout : [];
    const referenceCatalog = createContext.reference_catalog || {};
    const refLabels = { ...createRefLabelDefaults, ...(referenceCatalog.labels || {}) };
    const refs = {
      categories: referenceCatalog.categories || [],
      vendors: referenceCatalog.vendors || [],
      locations: referenceCatalog.locations || [],
      workGroups: referenceCatalog.work_groups || [],
      stockTypes: referenceCatalog.stock_types || [],
      assetTypes: referenceCatalog.asset_types || [],
      assetStatuses: referenceCatalog.asset_statuses || [],
      renewalCycles: referenceCatalog.renewal_cycles || [],
    };

    fillSelectWithRows(categorySelect, refLabels.category || createRefLabelDefaults.category, refs.categories);
    fillSelectWithRows(vendorSelect, refLabels.vendor || createRefLabelDefaults.vendor, refs.vendors);
    fillSelectWithRows(locationSelect, refLabels.location || createRefLabelDefaults.location, refs.locations);
    fillSelectWithRows(workGroupSelect, refLabels['work-group'] || createRefLabelDefaults['work-group'], refs.workGroups);
    fillSelectWithRows(stockTypeSelect, refLabels['stock-type'] || createRefLabelDefaults['stock-type'], refs.stockTypes);
    fillSelectWithRows(assetTypeSelect, refLabels['asset-type'] || createRefLabelDefaults['asset-type'], refs.assetTypes, (row) => row?.name, (row) => row?.name);
    fillSelectWithRows(assetStatusSelect, refLabels['asset-status'] || createRefLabelDefaults['asset-status'], refs.assetStatuses, (row) => row?.name, (row) => row?.name);
    fillSelectWithRows(renewalCycleSelect, refLabels['renewal-cycle'] || createRefLabelDefaults['renewal-cycle'], refs.renewalCycles, (row) => row?.name, (row) => row?.name);
    if (stockTypeSelect) stockTypeSelect.dataset.source = 'stock';

    const customRefItems = resolveCustomReferenceItemsFromCatalog(referenceCatalog, createCustomReferenceAliases);
    const categoryClassItems = customRefItems.category_class?.items || [];
    const categoryLabel = customRefItems.category_class?.tab?.name || refLabels.category || createRefLabelDefaults.category;
    if (categorySelect && categoryClassItems.length > 0) {
      const previousValue = categorySelect.value;
      const byName = new Map(refs.categories.map((row) => [row.name, row.id]));
      categorySelect.innerHTML =
        `<option value="">${escapeHtml(categoryLabel)}</option>` +
        categoryClassItems
          .map((item) => {
            const linkedCategoryId = byName.get(item.name);
            const value = linkedCategoryId ? String(linkedCategoryId) : `custom:${item.name}`;
            return `<option value="${escapeHtml(value)}">${escapeHtml(item.name)}</option>`;
          })
          .join('');
      if (previousValue && Array.from(categorySelect.options).some((option) => option.value === previousValue)) {
        categorySelect.value = previousValue;
      }
    }

    const leaseTypeItems = customRefItems.lease_type?.items || [];
    const renewalCycleLabel = customRefItems.lease_type?.tab?.name || refLabels['renewal-cycle'] || createRefLabelDefaults['renewal-cycle'];
    if (renewalCycleSelect && leaseTypeItems.length > 0) {
      const previousValue = renewalCycleSelect.value;
      const byName = new Set(refs.renewalCycles.map((row) => row.name));
      renewalCycleSelect.innerHTML =
        `<option value="">${escapeHtml(renewalCycleLabel)}</option>` +
        leaseTypeItems
          .map((item) => {
            const value = byName.has(item.name) ? item.name : `custom:${item.name}`;
            return `<option value="${escapeHtml(value)}">${escapeHtml(item.name)}</option>`;
          })
          .join('');
      if (previousValue && Array.from(renewalCycleSelect.options).some((option) => option.value === previousValue)) {
        renewalCycleSelect.value = previousValue;
      }
    }

    const internetItems = customRefItems.internet_contact?.items || [];
    const internetLabel = customRefItems.internet_contact?.tab?.name || '인터넷접점 대상여부';
    if (internetContactSelect) {
      const previousValue = internetContactSelect.value;
      internetContactSelect.innerHTML = `<option value="">${escapeHtml(internetLabel)}</option>` + optionMarkupByName(internetItems);
      if (previousValue && Array.from(internetContactSelect.options).some((option) => option.value === previousValue)) {
        internetContactSelect.value = previousValue;
      }
    }

    const assetOwnershipItems = customRefItems.asset_ownership?.items || [];
    const assetOwnershipLabel = customRefItems.asset_ownership?.tab?.name || '자산소유';
    if (assetOwnershipSelect) {
      const previousValue = assetOwnershipSelect.value;
      assetOwnershipSelect.innerHTML =
        `<option value="">${escapeHtml(assetOwnershipLabel)}</option>` +
        (assetOwnershipItems.length > 0 ? optionMarkupByName(assetOwnershipItems) : '');
      if (previousValue && Array.from(assetOwnershipSelect.options).some((option) => option.value === previousValue)) {
        assetOwnershipSelect.value = previousValue;
      }
    }

    const ownershipItems = customRefItems.ownership?.items || [];
    const ownershipLabelRaw = customRefItems.ownership?.tab?.name || '자산소유권';
    const ownershipLabel =
      normalizeTabName(ownershipLabelRaw) === normalizeTabName(refLabels.vendor || createRefLabelDefaults.vendor)
        ? '자산소유권'
        : ownershipLabelRaw;
    if (ownershipRefSelect) {
      const previousValue = ownershipRefSelect.value;
      ownershipRefSelect.innerHTML = `<option value="">${escapeHtml(ownershipLabel)}</option>` + optionMarkupByName(ownershipItems);
      ownershipRefSelect.dataset.source = ownershipItems.length > 0 ? 'custom' : 'none';
      if (previousValue && Array.from(ownershipRefSelect.options).some((option) => option.value === previousValue)) {
        ownershipRefSelect.value = previousValue;
      }
    }

    const quantityBasisItems = customRefItems.quantity_basis?.items || [];
    const quantityLabel = customRefItems.quantity_basis?.tab?.name || refLabels['stock-type'] || createRefLabelDefaults['stock-type'];
    if (stockTypeSelect && quantityBasisItems.length > 0) {
      const previousValue = stockTypeSelect.value;
      const byName = new Map(refs.stockTypes.map((row) => [row.name, row.id]));
      stockTypeSelect.innerHTML =
        `<option value="">${escapeHtml(quantityLabel)}</option>` +
        quantityBasisItems
          .map((item) => {
            const linkedStockId = byName.get(item.name);
            const value = linkedStockId ? String(linkedStockId) : `custom:${item.name}`;
            return `<option value="${escapeHtml(value)}">${escapeHtml(item.name)}</option>`;
          })
          .join('');
      stockTypeSelect.dataset.source = 'custom';
      if (previousValue && Array.from(stockTypeSelect.options).some((option) => option.value === previousValue)) {
        stockTypeSelect.value = previousValue;
      }
    }

    fieldLayout.forEach(updateFieldPresentation);
    renderDynamicFieldSections(fieldLayout, referenceCatalog);
  };

  const syncCreateContext = async () => {
    try {
      const context = await api('/api/v1/assets/create-context');
      applyCreateContext(context);
    } catch (e) {
      showToast(e.message, true);
    }
  };

  syncCreateContext();
  window.addEventListener('focus', syncCreateContext);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') syncCreateContext();
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      if (!form.reportValidity()) return;
      const fd = new FormData(form);
      const fixedAssetNumber = toNullable(fd.get('fixed_asset_number'));
      const managementNumber = toNullable(fd.get('asset_tag'));
      const resolvedAssetTag = managementNumber || fixedAssetNumber;
      if (!resolvedAssetTag) throw new Error('관리번호 또는 고정자산번호를 입력하세요.');

      const resolvedAssetType = toNullable(fd.get('asset_type'));
      let resolvedName = toNullable(fd.get('name'));
      if (!resolvedName && String(resolvedAssetType || '').toLowerCase() === 'pc') resolvedName = 'PC';
      if (!resolvedName) throw new Error('자산명을 입력하세요.');

      const noteParts = [];
      const assetMeta = {};
      const appendMeta = (key, value) => {
        const k = String(key || '').trim();
        const v = String(value || '').trim();
        if (!k || !v) return;
        assetMeta[k] = v;
      };
      supplementalNoteFields.forEach(([label, key]) => {
        const value = toNullable(fd.get(key));
        if (value) {
          const normalized = String(value).trim();
          noteParts.push(`${label}: ${normalized}`);
          appendMeta(label, normalized);
        }
      });
      const internetContactRef = toNullable(fd.get('internet_contact_ref'));
      if (internetContactRef) {
        const normalized = String(internetContactRef).trim();
        noteParts.push(`인터넷접점대상여부: ${normalized}`);
        appendMeta('인터넷접점대상여부', normalized);
      }
      const ownershipRef = toNullable(fd.get('ownership_ref'));
      if (ownershipRef) {
        const normalized = String(ownershipRef).trim();
        noteParts.push(`자산소유권: ${normalized}`);
        appendMeta('자산소유권', normalized);
      }

      const rawStockTypeValue = String(fd.get('stock_type_id') || '').trim();
      let resolvedStockTypeId = null;
      if (rawStockTypeValue.startsWith('custom:')) {
        const customStockName = rawStockTypeValue.slice('custom:'.length).trim();
        if (customStockName) {
          noteParts.push(`수량기준: ${customStockName}`);
          appendMeta('수량기준', customStockName);
        }
      } else {
        resolvedStockTypeId = toNullableNumber(rawStockTypeValue);
      }
      const rawCategoryValue = String(fd.get('category_id') || '').trim();
      let resolvedCategoryId = null;
      if (rawCategoryValue.startsWith('custom:')) {
        const customCategoryName = rawCategoryValue.slice('custom:'.length).trim();
        if (customCategoryName) {
          noteParts.push(`자산분류: ${customCategoryName}`);
          appendMeta('자산분류', customCategoryName);
        }
      } else {
        resolvedCategoryId = toNullableNumber(rawCategoryValue);
      }
      const rawRenewalCycleValue = String(fd.get('renewal_cycle') || '').trim();
      let resolvedRenewalCycle = null;
      if (rawRenewalCycleValue.startsWith('custom:')) {
        const customLeaseName = rawRenewalCycleValue.slice('custom:'.length).trim();
        if (customLeaseName) {
          noteParts.push(`임차: ${customLeaseName}`);
          appendMeta('임차', customLeaseName);
        }
      } else {
        resolvedRenewalCycle = toNullable(rawRenewalCycleValue);
      }

      const freeNotes = toNullable(fd.get('notes_input'));
      if (freeNotes) {
        const normalized = String(freeNotes).trim();
        noteParts.push(`메모: ${normalized}`);
        appendMeta('메모', normalized);
      }

      Array.from(form.querySelectorAll('[data-dynamic-asset-field="1"]')).forEach((fieldEl) => {
        if (
          !(fieldEl instanceof HTMLInputElement) &&
          !(fieldEl instanceof HTMLSelectElement) &&
          !(fieldEl instanceof HTMLTextAreaElement)
        ) {
          return;
        }
        const rawValue = toNullable(fieldEl.value);
        const normalized = String(rawValue || '').trim();
        const metaKey = String(fieldEl.dataset.metaKey || '').trim();
        const label = String(fieldEl.dataset.fieldLabel || metaKey || '추가 필드').trim();
        if (fieldEl.required && !normalized) {
          throw new Error(`${label} 값을 입력하세요.`);
        }
        if (!metaKey || !normalized) return;
        noteParts.push(`${metaKey}: ${normalized}`);
        appendMeta(metaKey, normalized);
      });

      const payload = {
        asset_tag: resolvedAssetTag,
        fixed_asset_number: fixedAssetNumber,
        name: resolvedName,
        asset_type: resolvedAssetType,
        asset_ownership: toNullable(fd.get('asset_ownership')),
        ownership_name: ownershipRef,
        hostname: toNullable(fd.get('hostname')),
        operating_ip: toNullable(fd.get('operating_ip')),
        other_ip: toNullable(fd.get('other_ip')),
        manufacturer: toNullable(fd.get('manufacturer')),
        maintenance_company: toNullable(fd.get('maintenance_company')),
        serial_number: toNullable(fd.get('serial_number')),
        model_number: toNullable(fd.get('model_number')),
        license_plan: toNullable(fd.get('sw_version')),
        purchase_date: toNullable(fd.get('purchase_date')),
        purchase_cost: toNullableNumber(fd.get('purchase_cost')),
        warranty_expiry: toNullable(fd.get('warranty_expiry')),
        contract_start_date: toNullable(fd.get('contract_start_date')),
        contract_end_date: toNullable(fd.get('contract_end_date')),
        renewal_cycle: resolvedRenewalCycle,
        status: fd.get('status'),
        notes: noteParts.length > 0 ? noteParts.join(' | ') : null,
        asset_meta: Object.keys(assetMeta).length > 0 ? assetMeta : null,
        category_id: resolvedCategoryId,
        vendor_id: toNullableNumber(fd.get('vendor_id')),
        location_id: toNullableNumber(fd.get('location_id')),
        work_group_id: toNullableNumber(fd.get('work_group_id')),
        stock_type_id: resolvedStockTypeId,
      };
      await api('/api/v1/assets', { method: 'POST', body: JSON.stringify(payload) });
      showToast('자산이 등록되었습니다');
      form.reset();
      await syncCreateContext();
    } catch (e) {
      showToast(e.message, true);
    }
  });
}

function initAssetListPage() {
  const bodyEl = document.getElementById('assetTableBody');
  const exportBtn = document.getElementById('assetExportBtn');
  const resultCountEl = document.getElementById('assetResultCount');
  const searchInput = document.getElementById('assetSearchInput');
  const typeFilter = document.getElementById('assetTypeFilter');
  const statusFilter = document.getElementById('assetStatusFilter');
  const categoryFilter = document.getElementById('assetCategoryFilter');
  const vendorFilter = document.getElementById('assetVendorFilter');
  const ownershipRefFilter = document.getElementById('assetOwnershipRefFilter');
  const ownershipFilter = document.getElementById('assetOwnershipFilter');
  const locationFilter = document.getElementById('assetLocationFilter');
  const workGroupFilter = document.getElementById('assetWorkGroupFilter');
  const stockTypeFilter = document.getElementById('assetStockTypeFilter');
  const advancedFiltersWrap = document.getElementById('assetAdvancedFilters');
  const filterToggleBtn = document.getElementById('assetFilterToggleBtn');
  const filterResetBtn = document.getElementById('assetFilterResetBtn');
  const pageSizeSelect = document.getElementById('assetPageSizeSelect');
  const pagePrevBtn = document.getElementById('assetPagePrevBtn');
  const pageNextBtn = document.getElementById('assetPageNextBtn');
  const pageInfoEl = document.getElementById('assetPageInfo');
  const sortBy = document.getElementById('assetSortBySelect');
  const sortOrder = document.getElementById('assetSortOrderSelect');
  const memoModal = document.getElementById('assetMemoModal');
  const memoForm = document.getElementById('assetMemoForm');
  const memoInput = document.getElementById('assetMemoInput');
  const memoCancelBtn = document.getElementById('assetMemoCancelBtn');
  const detailModal = document.getElementById('assetDetailModal');
  const detailBody = document.getElementById('assetDetailBody');
  const detailCloseBtn = document.getElementById('assetDetailCloseBtn');
  const detailCloseXBtn = document.getElementById('assetDetailCloseXBtn');
  const detailPrintBtn = document.getElementById('assetDetailPrintBtn');
  const editModal = document.getElementById('assetEditModal');
  const editForm = document.getElementById('assetEditForm');
  const editCancelBtn = document.getElementById('assetEditCancelBtn');
  const editCloseBtn = document.getElementById('assetEditCloseBtn');
  const historyModal = document.getElementById('assetHistoryModal');
  const historyBody = document.getElementById('assetHistoryBody');
  const historyCloseBtn = document.getElementById('assetHistoryCloseBtn');
  const thFixedAsset = document.getElementById('assetThFixedAsset');
  const thAssetTag = document.getElementById('assetThAssetTag');
  const thName = document.getElementById('assetThName');
  const thSerial = document.getElementById('assetThSerial');
  const thModel = document.getElementById('assetThModel');
  const thType = document.getElementById('assetThType');
  const thStatus = document.getElementById('assetThStatus');
  const thCategory = document.getElementById('assetThCategory');
  const thVendor = document.getElementById('assetThVendor');
  const thOwnershipRef = document.getElementById('assetThOwnershipRef');
  const thOwnership = document.getElementById('assetThOwnership');
  const thLocation = document.getElementById('assetThLocation');
  const thWorkGroup = document.getElementById('assetThWorkGroup');
  const thStockType = document.getElementById('assetThStockType');

  if (!bodyEl) return;

  let refs = { categories: [], vendors: [], locations: [], workGroups: [], stockTypes: [], assetTypes: [], assetStatuses: [], renewalCycles: [] };
  const refLabelDefaults = {
    'asset-type': '자산유형',
    'asset-status': '자산상태',
    category: '자산분류',
    vendor: '벤더',
    location: '위치',
    'work-group': '업무그룹',
    'stock-type': '수량기준',
  };
  const listCustomReferenceAliases = {
    category_class: ['자산분류', '카테고리'],
    lease_type: ['임차', '갱신주기'],
    internet_contact: ['인터넷접점 대상여부', '인터넷접점대상여부', '인터넷접점'],
    ownership: ['자산소유권', '소유권', '벤더'],
    asset_ownership: ['자산소유'],
    quantity_basis: ['수량기준', '재고형태', '재고 형태'],
  };
  let refLabels = { ...refLabelDefaults };
  const editNoteFieldMap = {
    fixed_asset_number: '고정자산번호',
    line_no: '번호',
    asset_ownership: '자산소유',
    hostname: 'HOSTNAME',
    operating_ip: '운영IP',
    other_ip: '기타IP',
    quantity: '수량',
    union_manager: '공제회담당',
    maintenance_manager: '유지관리담당',
    maintenance_status: '유지보수상태',
    location_detail: '상세위치',
    rack: 'RACK',
    manufacturer: '제작사',
    project_name: '도입사업명',
    parent_child_type: '모/자 구분',
    os_name: 'OS',
    sw_version: 'SW Version',
    cpu_model: 'CPU Model',
    cpu_core: 'CPU코어',
    memory_max: '메모리(최대)',
    memory_used: '메모리(사용)',
    memory_bank_max: '메모리(최대뱅크)',
    memory_bank_used: '메모리(사용뱅크)',
    disk_max: '디스크(최대)',
    disk_used: '디스크(사용)',
    nic1_ip: 'NIC1IP',
    vip1: 'VIP1',
    machine_type: 'MACHINE TYPE',
    remark: '비고',
    engineer: '담당엔지니어',
    maintenance_company: '유지관리업체',
    usage_purpose: '사용용도',
  };
  const structuredNoteLabelSet = new Set([
    ...Object.values(editNoteFieldMap),
    '인터넷접점대상여부',
    '자산소유권',
    '수량기준',
    '자산분류',
    '임차',
    '메모',
    '추가메모',
  ]);
  const parseStructuredNotes = (sourceOrAsset) => {
    const map = {};
    let source = '';
    if (sourceOrAsset && typeof sourceOrAsset === 'object' && !Array.isArray(sourceOrAsset)) {
      const obj = sourceOrAsset;
      source = String(obj.notes || '').trim();
      const meta = obj.asset_meta;
      if (meta && typeof meta === 'object' && !Array.isArray(meta)) {
        Object.entries(meta).forEach(([k, v]) => {
          const key = String(k || '').trim();
          const value = String(v || '').trim();
          if (!key || !value) return;
          map[key] = value;
        });
      }
    } else {
      source = String(sourceOrAsset || '').trim();
    }
    const free = [];
    if (!source) return { map, free };
    source.split(/\s*\|\s*/).forEach((chunk) => {
      const line = String(chunk || '').trim();
      if (!line) return;
      const match = line.match(/^([^:：]+)\s*[:：]\s*(.*)$/);
      if (!match) {
        free.push(line);
        return;
      }
      const key = String(match[1] || '').trim();
      const value = String(match[2] || '').trim();
      if (!key || !value) {
        free.push(line);
        return;
      }
      if (!map[key]) map[key] = value;
    });
    return { map, free };
  };
  const setNameSelect = (el, items, selectedName, allLabel) => {
    if (!el) return;
    const unique = [...new Set((items || []).filter(Boolean).map((item) => String(item).trim()).filter(Boolean))];
    if (selectedName && !unique.includes(String(selectedName))) unique.push(String(selectedName));
    el.innerHTML =
      `<option value="">${escapeHtml(allLabel)}</option>` +
      unique.map((name) => `<option value="${escapeHtml(name)}">${escapeHtml(name)}</option>`).join('');
    if (selectedName && unique.includes(String(selectedName))) el.value = String(selectedName);
  };
  const setIdOrCustomSelect = (el, customItems, refItems, selectedId, selectedCustomName, allLabel) => {
    if (!el) return;
    const byName = new Map((refItems || []).map((row) => [row.name, row.id]));
    const customNames = [...new Set((customItems || []).map((row) => row.name).filter(Boolean))];
    if (customNames.length === 0) {
      el.innerHTML =
        `<option value="">${escapeHtml(allLabel)}</option>` +
        (refItems || []).map((row) => `<option value="${escapeHtml(row.id)}">${escapeHtml(row.name)}</option>`).join('');
      if (selectedId !== null && selectedId !== undefined) el.value = String(selectedId);
      return;
    }
    el.innerHTML =
      `<option value="">${escapeHtml(allLabel)}</option>` +
      customNames
        .map((name) => {
          const refId = byName.get(name);
          const value = refId ? String(refId) : `custom:${name}`;
          return `<option value="${escapeHtml(value)}">${escapeHtml(name)}</option>`;
        })
        .join('');
    if (selectedId !== null && selectedId !== undefined) {
      el.value = String(selectedId);
      if (el.value === String(selectedId)) return;
    }
    if (selectedCustomName) {
      const asCustom = `custom:${selectedCustomName}`;
      const exists = [...el.options].some((opt) => opt.value === asCustom);
      if (!exists) el.insertAdjacentHTML('beforeend', `<option value="${escapeHtml(asCustom)}">${escapeHtml(selectedCustomName)}</option>`);
      el.value = asCustom;
    }
  };
  const memoState = { assetId: null };
  const detailState = { asset: null };
  const editState = { assetId: null, rawNotes: '', notesInputBaseline: '', assetMeta: null };
  let assetFieldLayout = [];
  let customRefItems = {};
  let dynamicFilters = [];
  let activeSortKey = sortBy?.value || 'id';
  let activeSortOrder = sortOrder?.value || 'desc';
  let currentPage = 1;
  let currentPageSize = Number(pageSizeSelect?.value || 50) || 50;
  let currentTotal = 0;
  let hasLoadedContext = false;
  const isAllPageSizeMode = () => String(pageSizeSelect?.value || '') === 'all';
  const headerSortDefs = [
    { el: thFixedAsset, key: 'fixed_asset_number' },
    { el: thAssetTag, key: 'asset_tag' },
    { el: thName, key: 'name' },
    { el: thSerial, key: 'serial_number' },
    { el: thModel, key: 'model_number' },
    { el: thType, key: 'asset_type' },
    { el: thStatus, key: 'status' },
    { el: thCategory, key: 'category' },
    { el: thVendor, key: 'vendor' },
    { el: thOwnershipRef, key: 'ownership_ref' },
    { el: thOwnership, key: 'asset_ownership' },
    { el: thLocation, key: 'location' },
    { el: thWorkGroup, key: 'work_group' },
    { el: thStockType, key: 'stock_type' },
  ];
  const serverSortableKeys = new Set([
    'id',
    'fixed_asset_number',
    'asset_tag',
    'name',
    'serial_number',
    'model_number',
    'asset_type',
    'status',
    'category',
    'vendor',
    'ownership_ref',
    'asset_ownership',
    'location',
    'work_group',
    'stock_type',
    'purchase_date',
    'purchase_cost',
    'contract_end_date',
    'created_at',
  ]);
  const resolveCustomReferenceItemsFromListContext = (catalog) => {
    const tabs = Array.isArray(catalog?.custom_tabs) ? catalog.custom_tabs : [];
    const tabByNormalized = new Map(tabs.map((tab) => [normalizeTabName(tab.name), tab]));
    const resolveTab = (rawNames) => {
      const aliases = (Array.isArray(rawNames) ? rawNames : [rawNames]).map((name) => normalizeTabName(name)).filter(Boolean);
      if (aliases.length === 0) return null;
      for (const alias of aliases) {
        const exact = tabByNormalized.get(alias);
        if (exact) return exact;
      }
      return (
        tabs.find((tab) => {
          const normalizedTab = normalizeTabName(tab.name);
          return aliases.some((alias) => normalizedTab.includes(alias) || alias.includes(normalizedTab));
        }) || null
      );
    };
    const result = {};
    Object.entries(listCustomReferenceAliases).forEach(([key, names]) => {
      const tab = resolveTab(names);
      if (!tab) return;
      result[key] = { tab, items: Array.isArray(tab.items) ? tab.items : [] };
    });
    return result;
  };
  const getOwnershipRefLabel = () => {
    const raw = customRefItems.ownership?.tab?.name || '자산소유권';
    return normalizeTabName(raw) === normalizeTabName(refLabels.vendor || refLabelDefaults.vendor) ? '자산소유권' : raw;
  };

  const applyReferenceLabels = () => {
    const typeLabel = refLabels['asset-type'] || refLabelDefaults['asset-type'];
    const statusLabel = refLabels['asset-status'] || refLabelDefaults['asset-status'];
    const categoryLabel = refLabels.category || refLabelDefaults.category;
    const vendorLabel = refLabels.vendor || refLabelDefaults.vendor;
    const ownershipRefLabel = getOwnershipRefLabel();
    const locationLabel = refLabels.location || refLabelDefaults.location;
    const workGroupLabel = refLabels['work-group'] || refLabelDefaults['work-group'];
    const stockTypeLabel = refLabels['stock-type'] || refLabelDefaults['stock-type'];

    if (thType) thType.textContent = typeLabel;
    if (thStatus) thStatus.textContent = statusLabel;
    if (thCategory) thCategory.textContent = categoryLabel;
    if (thVendor) thVendor.textContent = vendorLabel;
    if (thOwnershipRef) thOwnershipRef.textContent = ownershipRefLabel;
    if (thLocation) thLocation.textContent = locationLabel;
    if (thWorkGroup) thWorkGroup.textContent = workGroupLabel;
    if (thStockType) thStockType.textContent = stockTypeLabel;

    const typeFilterAll = typeFilter?.querySelector('option[value=""]');
    if (typeFilterAll) typeFilterAll.textContent = typeLabel;
    const statusFilterAll = statusFilter?.querySelector('option[value=""]');
    if (statusFilterAll) statusFilterAll.textContent = statusLabel;
    const categoryFilterAll = categoryFilter?.querySelector('option[value=""]');
    if (categoryFilterAll) categoryFilterAll.textContent = categoryLabel;
    const vendorFilterAll = vendorFilter?.querySelector('option[value=""]');
    if (vendorFilterAll) vendorFilterAll.textContent = vendorLabel;
    const ownershipRefFilterAll = ownershipRefFilter?.querySelector('option[value=""]');
    if (ownershipRefFilterAll) ownershipRefFilterAll.textContent = ownershipRefLabel;
    const ownershipFilterAll = ownershipFilter?.querySelector('option[value=""]');
    if (ownershipFilterAll) ownershipFilterAll.textContent = '자산소유';
    const locationFilterAll = locationFilter?.querySelector('option[value=""]');
    if (locationFilterAll) locationFilterAll.textContent = locationLabel;
    const workGroupFilterAll = workGroupFilter?.querySelector('option[value=""]');
    if (workGroupFilterAll) workGroupFilterAll.textContent = workGroupLabel;
    const stockTypeFilterAll = stockTypeFilter?.querySelector('option[value=""]');
    if (stockTypeFilterAll) stockTypeFilterAll.textContent = stockTypeLabel;

  };
  const updateFilterToggleLabel = () => {
    if (!filterToggleBtn) return;
    const advancedFilters = [vendorFilter, ownershipRefFilter, locationFilter, workGroupFilter, stockTypeFilter, ...dynamicFilters.map((item) => item.el)];
    const activeCount = advancedFilters.filter((el) => el && String(el.value || '').trim() !== '').length;
    const baseLabel = advancedFiltersWrap?.classList.contains('hidden') ? '상세 필터 열기' : '상세 필터 닫기';
    filterToggleBtn.textContent = activeCount > 0 ? `${baseLabel} (${activeCount})` : baseLabel;
  };

  const refName = (items, id) => {
    if (!id) return '-';
    const found = items.find((i) => i.id === id);
    return found ? found.name : `#${id}`;
  };
  const getNoteValueByTabName = (map, tabName) => {
    const target = normalizeTabName(tabName);
    if (!target) return '';
    const entries = Object.entries(map || {});
    for (const [key, value] of entries) {
      if (normalizeTabName(key) === target && String(value || '').trim() !== '') return String(value);
    }
    return '';
  };
  const syncDynamicFilters = (customRows, groupOrder) => {
    if (!advancedFiltersWrap) return;
    const prevValues = new Map(dynamicFilters.map((item) => [item.tab.id, item.el.value]));
    advancedFiltersWrap.querySelectorAll('[data-dynamic-filter="1"]').forEach((el) => el.remove());
    dynamicFilters = [];

    const excludedTabIds = new Set(
      ['category_class', 'ownership', 'asset_ownership', 'quantity_basis', 'lease_type', 'internet_contact']
        .map((key) => customRefItems?.[key]?.tab?.id)
        .filter(Boolean)
    );
    const rows = (customRows || []).filter((row) => row?.tab && !excludedTabIds.has(row.tab.id) && (row.items || []).length > 0);
    if (!rows.length) return;

    const orderTokens = Array.isArray(groupOrder?.order) ? groupOrder.order.map((token) => String(token)) : [];
    const rank = (tabId) => {
      const token = `custom:${tabId}`;
      const idx = orderTokens.indexOf(token);
      return idx < 0 ? Number.MAX_SAFE_INTEGER : idx;
    };
    rows.sort((a, b) => {
      const ar = rank(a.tab.id);
      const br = rank(b.tab.id);
      if (ar !== br) return ar - br;
      return (a.tab.sort_order || 0) - (b.tab.sort_order || 0) || (a.tab.id || 0) - (b.tab.id || 0);
    });

    rows.forEach((row) => {
      const select = document.createElement('select');
      select.dataset.dynamicFilter = '1';
      select.dataset.tabId = String(row.tab.id);
      select.innerHTML = `<option value="">${escapeHtml(row.tab.name)}</option>` + row.items.map((item) => `<option value="${escapeHtml(item.name)}">${escapeHtml(item.name)}</option>`).join('');
      const previous = prevValues.get(row.tab.id);
      if (previous && row.items.some((item) => item.name === previous)) select.value = previous;
      select.addEventListener('change', () => {
        currentPage = 1;
        updateFilterToggleLabel();
        refresh();
      });
      advancedFiltersWrap.appendChild(select);
      dynamicFilters.push({ tab: row.tab, el: select });
    });
  };

  const syncHeaderSortUI = () => {
    headerSortDefs.forEach(({ el, key }) => {
      if (!el) return;
      el.classList.add('sortable');
      el.classList.remove('sort-disabled');
      el.classList.remove('sorted-asc', 'sorted-desc');
      if (key === activeSortKey) el.classList.add(activeSortOrder === 'asc' ? 'sorted-asc' : 'sorted-desc');
    });
  };

  const collectNoteFilters = () => {
    const filters = [];
    const ownershipLabel = customRefItems.ownership?.tab?.name || '자산소유권';
    const categoryLabel = customRefItems.category_class?.tab?.name || '자산분류';
    const quantityLabel = customRefItems.quantity_basis?.tab?.name || '수량기준';
    if (ownershipFilter?.value) filters.push({ key: '자산소유', value: ownershipFilter.value });
    if (ownershipRefFilter?.value) filters.push({ key: ownershipLabel, value: ownershipRefFilter.value });
    if (categoryFilter?.value && String(categoryFilter.value).startsWith('custom:')) {
      filters.push({ key: categoryLabel, value: String(categoryFilter.value).slice('custom:'.length) });
    }
    if (stockTypeFilter?.value && String(stockTypeFilter.value).startsWith('custom:')) {
      filters.push({ key: quantityLabel, value: String(stockTypeFilter.value).slice('custom:'.length) });
    }
    dynamicFilters.forEach((dynamic) => {
      const selected = dynamic?.el?.value || '';
      if (!selected) return;
      filters.push({ key: dynamic.tab.name, value: selected });
    });
    return filters.filter((row) => String(row.key || '').trim() && String(row.value || '').trim());
  };

  const queryString = ({ includePage = false, includeNoteFilters = true, page = null, pageSize = null, forcePage = false } = {}) => {
    const p = new URLSearchParams();
    if (searchInput.value.trim()) p.set('q', searchInput.value.trim());
    if (typeFilter.value) p.set('asset_type', typeFilter.value);
    if (statusFilter.value) p.set('status', statusFilter.value);
    if (categoryFilter?.value && !String(categoryFilter.value).startsWith('custom:')) p.set('category_id', categoryFilter.value);
    if (vendorFilter?.value) p.set('vendor_id', vendorFilter.value);
    if (locationFilter?.value) p.set('location_id', locationFilter.value);
    if (workGroupFilter?.value) p.set('work_group_id', workGroupFilter.value);
    if (stockTypeFilter?.value && !String(stockTypeFilter.value).startsWith('custom:')) p.set('stock_type_id', stockTypeFilter.value);
    if (includeNoteFilters) {
      collectNoteFilters().forEach((row) => p.append('note_filter', `${row.key}: ${row.value}`));
    }
    if (includePage && (forcePage || !isAllPageSizeMode())) {
      p.set('page', String(page || currentPage));
      p.set('page_size', String(pageSize || currentPageSize));
    }
    const serverSortKey = serverSortableKeys.has(activeSortKey) ? activeSortKey : 'id';
    p.set('sort_by', serverSortKey);
    p.set('sort_order', activeSortOrder || 'desc');
    return p.toString();
  };

  const setSelectOptions = (el, items, allLabel, labeler = (item) => item.name) => {
    if (!el) return;
    const prev = el.value;
    el.replaceChildren();
    const defaultOption = document.createElement('option');
    defaultOption.value = '';
    defaultOption.textContent = allLabel;
    el.append(defaultOption);
    for (const item of items) {
      const option = document.createElement('option');
      option.value = String(item.id);
      option.textContent = String(labeler(item) || '');
      el.append(option);
    }
    if (prev && items.some((item) => String(item.id) === prev)) el.value = prev;
  };

  const setCodeOptions = (el, items, allLabel, labeler) => {
    if (!el) return;
    const prev = el.value;
    el.replaceChildren();
    const defaultOption = document.createElement('option');
    defaultOption.value = '';
    defaultOption.textContent = allLabel;
    el.append(defaultOption);
    for (const item of items) {
      const option = document.createElement('option');
      option.value = String(item.name || '');
      option.textContent = String(labeler(item) || '');
      el.append(option);
    }
    if (prev && items.some((item) => item.name === prev)) el.value = prev;
  };
  const setNameFilterOptions = (el, names, allLabel) => {
    if (!el) return;
    const prev = el.value;
    const unique = [...new Set((names || []).map((name) => String(name || '').trim()).filter(Boolean))];
    el.replaceChildren();
    const defaultOption = document.createElement('option');
    defaultOption.value = '';
    defaultOption.textContent = allLabel;
    el.append(defaultOption);
    for (const name of unique) {
      const option = document.createElement('option');
      option.value = name;
      option.textContent = name;
      el.append(option);
    }
    if (prev && unique.includes(prev)) el.value = prev;
  };
  const setIdOrCustomFilterOptions = (el, refItems, customItems, allLabel) => {
    if (!el) return;
    const prev = el.value;
    const byName = new Map((refItems || []).map((row) => [row.name, row.id]));
    const customNames = [...new Set((customItems || []).map((row) => row.name).filter(Boolean))];
    el.replaceChildren();
    const defaultOption = document.createElement('option');
    defaultOption.value = '';
    defaultOption.textContent = allLabel;
    el.append(defaultOption);
    if (customNames.length > 0) {
      for (const name of customNames) {
        const option = document.createElement('option');
        const refId = byName.get(name);
        option.value = refId ? String(refId) : `custom:${name}`;
        option.textContent = name;
        el.append(option);
      }
    } else {
      for (const row of refItems || []) {
        const option = document.createElement('option');
        option.value = String(row.id);
        option.textContent = String(row.name || '');
        el.append(option);
      }
    }
    const values = [...el.options].map((opt) => opt.value);
    if (prev && values.includes(prev)) el.value = prev;
  };
  const getStructuredMapFromAsset = (asset) => parseStructuredNotes(asset).map;
  const getNoteValue = (map, ...keys) => {
    for (const key of keys) {
      if (!key) continue;
      const v = map[key];
      if (v !== undefined && v !== null && String(v).trim() !== '') return String(v);
    }
    return '';
  };
  const render = (assets) => {
    if (resultCountEl) resultCountEl.textContent = `조회 결과 ${currentTotal}건`;
    if (pageInfoEl && !isAllPageSizeMode()) {
      const totalPage = Math.max(1, Math.ceil(currentTotal / Math.max(1, currentPageSize)));
      pageInfoEl.textContent = `${currentPage} / ${totalPage}`;
      if (pagePrevBtn) pagePrevBtn.disabled = currentPage <= 1;
      if (pageNextBtn) pageNextBtn.disabled = currentPage >= totalPage;
    } else if (pageInfoEl) {
      pageInfoEl.textContent = '전체';
      if (pagePrevBtn) pagePrevBtn.disabled = true;
      if (pageNextBtn) pageNextBtn.disabled = true;
    }
    if (!assets.length) {
      bodyEl.replaceChildren();
      const tr = document.createElement('tr');
      const td = document.createElement('td');
      td.colSpan = 15;
      td.className = 'page-sub';
      td.textContent = '조건에 맞는 자산이 없습니다.';
      tr.append(td);
      bodyEl.append(tr);
      return;
    }
    bodyEl.replaceChildren();
    const createCell = (value, code = false) => {
      const td = document.createElement('td');
      if (code) {
        const codeEl = document.createElement('code');
        codeEl.textContent = value;
        td.append(codeEl);
      } else {
        td.textContent = value;
      }
      return td;
    };
    const createStatusCell = (statusValue) => {
      const td = document.createElement('td');
      const chip = document.createElement('span');
      chip.className = `status-chip ${getAssetStatusBadgeClass(statusValue, refs.assetStatuses)}`.trim();
      chip.textContent = String(statusLabelMap[statusValue] || statusValue || '-');
      td.append(chip);
      return td;
    };
    const createActionButton = (action, id, title, icon, extraClass = '', notes = '') => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = `ghost icon-action-btn ${extraClass}`.trim();
      btn.dataset.action = action;
      btn.dataset.id = String(id);
      if (action === 'memo') btn.dataset.notes = encodeURIComponent(notes || '');
      btn.title = title;
      btn.setAttribute('aria-label', title);
      btn.textContent = icon;
      return btn;
    };
    for (const a of assets) {
      const map = getStructuredMapFromAsset(a);
      const categoryLabel = customRefItems.category_class?.tab?.name;
      const quantityLabel = customRefItems.quantity_basis?.tab?.name;
      const ownershipRefVal = a.ownership_name || getNoteValue(map, '자산소유권', customRefItems.ownership?.tab?.name) || '-';
      const assetOwnershipVal = a.asset_ownership || getNoteValue(map, '자산소유') || '-';
      const tr = document.createElement('tr');
      tr.className = 'asset-row-clickable';
      tr.dataset.assetId = String(a.id);

      tr.append(createCell(getNoteValue(map, '고정자산번호') || '-', true));
      tr.append(createCell(String(a.asset_tag || '-'), true));
      tr.append(createCell(String(a.name || '-')));
      tr.append(createCell(String(a.serial_number || '-')));
      tr.append(createCell(String(a.model_number || '-')));
      tr.append(createCell(String(assetTypeLabelMap[a.asset_type] || a.asset_type || '-')));
      tr.append(createStatusCell(a.status));
      tr.append(createCell(String(getNoteValue(map, '자산분류', categoryLabel) || refName(refs.categories, a.category_id))));
      tr.append(createCell(String(refName(refs.vendors, a.vendor_id))));
      tr.append(createCell(String(ownershipRefVal)));
      tr.append(createCell(String(assetOwnershipVal)));
      tr.append(createCell(String(refName(refs.locations, a.location_id))));
      tr.append(createCell(String(refName(refs.workGroups, a.work_group_id))));
      tr.append(createCell(String(getNoteValue(map, '수량기준', quantityLabel) || refName(refs.stockTypes, a.stock_type_id))));

      const actionTd = document.createElement('td');
      const actionWrap = document.createElement('div');
      actionWrap.className = 'ref-actions';
      actionWrap.append(createActionButton('memo', a.id, '메모', '📝', `memo-btn ${a.notes ? 'has-note' : ''}`, a.notes || ''));
      actionWrap.append(createActionButton('edit', a.id, '수정', '✏️'));
      actionWrap.append(createActionButton('history', a.id, '이력', '🕘'));
      actionWrap.append(createActionButton('delete', a.id, '삭제', '🗑'));
      actionTd.append(actionWrap);
      tr.append(actionTd);
      bodyEl.append(tr);
    }
  };

  const closeMemoModal = () => {
    memoModal?.classList.add('hidden');
    memoState.assetId = null;
    if (memoForm) memoForm.reset();
  };

  const closeDetailModal = () => {
    detailModal?.classList.add('hidden');
    if (detailBody) detailBody.replaceChildren();
    detailState.asset = null;
  };

  const closeEditModal = () => {
    editModal?.classList.add('hidden');
    editState.assetId = null;
    editState.rawNotes = '';
    editState.notesInputBaseline = '';
    editState.assetMeta = null;
    editForm?.reset();
  };

  const closeHistoryModal = () => {
    historyModal?.classList.add('hidden');
    if (historyBody) historyBody.replaceChildren();
  };

  const setRefIdSelect = (el, items, selected, allLabel = '선택') => {
    if (!el) return;
    el.replaceChildren();
    const defaultOption = document.createElement('option');
    defaultOption.value = '';
    defaultOption.textContent = allLabel;
    el.append(defaultOption);
    for (const item of items) {
      const option = document.createElement('option');
      option.value = String(item.id);
      option.textContent = String(item.name || '');
      el.append(option);
    }
    if (selected !== null && selected !== undefined) el.value = String(selected);
  };

  const setRefCodeSelect = (el, items, selected, allLabel = '선택') => {
    if (!el) return;
    el.replaceChildren();
    const defaultOption = document.createElement('option');
    defaultOption.value = '';
    defaultOption.textContent = allLabel;
    el.append(defaultOption);
    for (const item of items) {
      const option = document.createElement('option');
      option.value = String(item.name || '');
      option.textContent = String(item.name || '');
      el.append(option);
    }
    if (selected !== null && selected !== undefined) el.value = String(selected);
  };

  const fillEditForm = (asset) => {
    if (!editForm) return;
    editState.assetId = asset.id;
    editState.rawNotes = asset.notes || '';
    editState.assetMeta = asset.asset_meta && typeof asset.asset_meta === 'object' ? asset.asset_meta : null;
    const parsed = parseStructuredNotes(asset);
    const noteMap = parsed.map;
    editForm.elements.fixed_asset_number.value = asset.fixed_asset_number || noteMap['고정자산번호'] || '';
    editForm.elements.asset_tag.value = asset.asset_tag || '';
    editForm.elements.line_no.value = noteMap['번호'] || '';
    setNameSelect(
      editForm.elements.asset_ownership,
      (customRefItems.asset_ownership?.items || []).map((row) => row.name),
      asset.asset_ownership || noteMap['자산소유'],
      customRefItems.asset_ownership?.tab?.name || '자산소유'
    );
    editForm.elements.name.value = asset.name || '';
    editForm.elements.hostname.value = asset.hostname || noteMap.HOSTNAME || '';
    editForm.elements.operating_ip.value = asset.operating_ip || noteMap['운영IP'] || '';
    editForm.elements.other_ip.value = asset.other_ip || noteMap['기타IP'] || '';
    editForm.elements.quantity.value = noteMap['수량'] || '';
    editForm.elements.union_manager.value = noteMap['공제회담당'] || '';
    editForm.elements.maintenance_manager.value = noteMap['유지관리담당'] || '';
    editForm.elements.maintenance_status.value = noteMap['유지보수상태'] || '';
    editForm.elements.location_detail.value = noteMap['상세위치'] || '';
    editForm.elements.rack.value = noteMap.RACK || '';
    editForm.elements.manufacturer.value = asset.manufacturer || noteMap['제작사'] || '';
    editForm.elements.project_name.value = noteMap['도입사업명'] || '';
    editForm.elements.parent_child_type.value = noteMap['모/자 구분'] || '';
    editForm.elements.os_name.value = noteMap.OS || '';
    editForm.elements.sw_version.value = noteMap['SW Version'] || asset.license_plan || '';
    editForm.elements.cpu_model.value = noteMap['CPU Model'] || '';
    editForm.elements.cpu_core.value = noteMap['CPU코어'] || '';
    editForm.elements.memory_max.value = noteMap['메모리(최대)'] || '';
    editForm.elements.memory_used.value = noteMap['메모리(사용)'] || '';
    editForm.elements.memory_bank_max.value = noteMap['메모리(최대뱅크)'] || '';
    editForm.elements.memory_bank_used.value = noteMap['메모리(사용뱅크)'] || '';
    editForm.elements.disk_max.value = noteMap['디스크(최대)'] || '';
    editForm.elements.disk_used.value = noteMap['디스크(사용)'] || '';
    editForm.elements.nic1_ip.value = noteMap.NIC1IP || '';
    editForm.elements.vip1.value = noteMap.VIP1 || '';
    editForm.elements.machine_type.value = noteMap['MACHINE TYPE'] || '';
    editForm.elements.remark.value = noteMap.비고 || '';
    editForm.elements.engineer.value = noteMap.담당엔지니어 || '';
    editForm.elements.maintenance_company.value = asset.maintenance_company || noteMap.유지관리업체 || '';
    editForm.elements.usage_purpose.value = noteMap.사용용도 || '';
    const fallbackMemoLines = Object.entries(noteMap)
      .filter(([key]) => !structuredNoteLabelSet.has(key))
      .map(([key, value]) => `${key}: ${value}`);
    let memoInitial = [noteMap.메모 || noteMap.추가메모 || '', ...fallbackMemoLines, ...parsed.free].filter(Boolean).join('\n');
    if (!memoInitial && String(asset.notes || '').trim()) memoInitial = String(asset.notes).trim();
    editState.notesInputBaseline = memoInitial;
    editForm.elements.notes_input.value = memoInitial;
    setNameSelect(
      editForm.elements.internet_contact_ref,
      (customRefItems.internet_contact?.items || []).map((row) => row.name),
      noteMap['인터넷접점대상여부'],
      customRefItems.internet_contact?.tab?.name || '인터넷접점 대상여부'
    );
    setNameSelect(
      editForm.elements.ownership_ref,
      (customRefItems.ownership?.items || []).map((row) => row.name),
      asset.ownership_name || noteMap.자산소유권 || getNoteValue(noteMap, customRefItems.ownership?.tab?.name),
      getOwnershipRefLabel()
    );
    setIdOrCustomSelect(
      editForm.elements.category_id,
      customRefItems.category_class?.items || [],
      refs.categories,
      asset.category_id,
      noteMap.자산분류,
      customRefItems.category_class?.tab?.name || '자산분류'
    );
    setIdOrCustomSelect(
      editForm.elements.stock_type_id,
      customRefItems.quantity_basis?.items || [],
      refs.stockTypes,
      asset.stock_type_id,
      noteMap.수량기준,
      customRefItems.quantity_basis?.tab?.name || '수량기준'
    );
    setNameSelect(
      editForm.elements.renewal_cycle,
      [...new Set([...(refs.renewalCycles || []).map((row) => row.name), ...(customRefItems.lease_type?.items || []).map((row) => row.name)])],
      noteMap.임차 || asset.renewal_cycle,
      customRefItems.lease_type?.tab?.name || '임차'
    );
    editForm.elements.purchase_date.value = asset.purchase_date || '';
    editForm.elements.purchase_cost.value = asset.purchase_cost ?? '';
    editForm.elements.warranty_expiry.value = asset.warranty_expiry || '';
    editForm.elements.contract_start_date.value = asset.contract_start_date || '';
    editForm.elements.contract_end_date.value = asset.contract_end_date || '';
    setRefIdSelect(editForm.elements.vendor_id, refs.vendors, asset.vendor_id, refLabels.vendor || refLabelDefaults.vendor);
    setRefIdSelect(editForm.elements.location_id, refs.locations, asset.location_id, '위치');
    setRefIdSelect(editForm.elements.work_group_id, refs.workGroups, asset.work_group_id, '업무그룹');
    setRefCodeSelect(editForm.elements.asset_type, refs.assetTypes, asset.asset_type, '자산 유형');
    setRefCodeSelect(editForm.elements.status, refs.assetStatuses, asset.status, '자산 상태');
  };

  const renderDetail = (asset) => {
    if (!detailBody) return;
    const parsedNotes = parseStructuredNotes(asset);
    const typeLabel = refLabels['asset-type'] || refLabelDefaults['asset-type'];
    const statusLabel = refLabels['asset-status'] || refLabelDefaults['asset-status'];
    const categoryLabel = refLabels.category || refLabelDefaults.category;
    const vendorLabel = refLabels.vendor || refLabelDefaults.vendor;
    const ownershipRefLabel = getOwnershipRefLabel();
    const locationLabel = refLabels.location || refLabelDefaults.location;
    const workGroupLabel = refLabels['work-group'] || refLabelDefaults['work-group'];
    const stockTypeLabel = refLabels['stock-type'] || refLabelDefaults['stock-type'];
    const summaryRows = [
      ['고정자산번호', getNoteValue(parsedNotes.map, '고정자산번호') || '-'],
      ['관리번호', asset.asset_tag || '-'],
      ['번호', getNoteValue(parsedNotes.map, '번호') || '-'],
      ['자산명', asset.name || '-'],
      [typeLabel, assetTypeLabelMap[asset.asset_type] || asset.asset_type || '-'],
      [statusLabel, statusLabelMap[asset.status] || asset.status || '-'],
      [categoryLabel, getNoteValue(parsedNotes.map, '자산분류', customRefItems.category_class?.tab?.name) || refName(refs.categories, asset.category_id)],
      [vendorLabel, refName(refs.vendors, asset.vendor_id)],
      [locationLabel, refName(refs.locations, asset.location_id)],
      [workGroupLabel, refName(refs.workGroups, asset.work_group_id)],
      [stockTypeLabel, getNoteValue(parsedNotes.map, '수량기준', customRefItems.quantity_basis?.tab?.name) || refName(refs.stockTypes, asset.stock_type_id)],
      ['인터넷접점 대상여부', getNoteValue(parsedNotes.map, '인터넷접점대상여부', '인터넷접점 대상여부', customRefItems.internet_contact?.tab?.name) || '-'],
      [ownershipRefLabel, asset.ownership_name || getNoteValue(parsedNotes.map, '자산소유권', customRefItems.ownership?.tab?.name) || '-'],
      ['자산소유', asset.asset_ownership || getNoteValue(parsedNotes.map, '자산소유') || '-'],
    ];
    const leaseTabLabel = customRefItems.lease_type?.tab?.name;
    const lifecycleRows = [
      ['도입일 (무상시작)', formatDateKR(asset.purchase_date)],
      ['유상 시작일', formatDateKR(asset.contract_start_date)],
      ['유상 종료', formatDateKR(asset.contract_end_date)],
      ['EOS예정일', formatDateKR(asset.warranty_expiry)],
      ['임차', getNoteValue(parsedNotes.map, '임차', leaseTabLabel) || asset.renewal_cycle || '-'],
      ['유지보수상태', getNoteValue(parsedNotes.map, '유지보수상태') || '-'],
      ['도입금액', formatNumberKR(asset.purchase_cost)],
      ['도입사업명', getNoteValue(parsedNotes.map, '도입사업명') || '-'],
      ['제작사', getNoteValue(parsedNotes.map, '제작사') || '-'],
      ['등록일시', formatDateTimeKR(asset.created_at)],
    ];
    const operationRows = [
      ['HOSTNAME', getNoteValue(parsedNotes.map, 'HOSTNAME') || '-'],
      ['운영IP', getNoteValue(parsedNotes.map, '운영IP') || '-'],
      ['기타IP', getNoteValue(parsedNotes.map, '기타IP') || '-'],
      ['상세위치', getNoteValue(parsedNotes.map, '상세위치') || '-'],
      ['RACK', getNoteValue(parsedNotes.map, 'RACK') || '-'],
    ];
    const specRows = [
      ['모델명', asset.model_number || '-'],
      ['시리얼', asset.serial_number || '-'],
      ['OS', getNoteValue(parsedNotes.map, 'OS') || '-'],
      ['SW Version', getNoteValue(parsedNotes.map, 'SW Version') || asset.license_plan || '-'],
      ['CPU Model', getNoteValue(parsedNotes.map, 'CPU Model') || '-'],
      ['CPU코어', getNoteValue(parsedNotes.map, 'CPU코어') || '-'],
      ['메모리(최대)', getNoteValue(parsedNotes.map, '메모리(최대)') || '-'],
      ['메모리(사용)', getNoteValue(parsedNotes.map, '메모리(사용)') || '-'],
      ['메모리(최대뱅크)', getNoteValue(parsedNotes.map, '메모리(최대뱅크)') || '-'],
      ['메모리(사용뱅크)', getNoteValue(parsedNotes.map, '메모리(사용뱅크)') || '-'],
      ['디스크(최대)', getNoteValue(parsedNotes.map, '디스크(최대)') || '-'],
      ['디스크(사용)', getNoteValue(parsedNotes.map, '디스크(사용)') || '-'],
      ['NIC1IP', getNoteValue(parsedNotes.map, 'NIC1IP') || '-'],
      ['VIP1', getNoteValue(parsedNotes.map, 'VIP1') || '-'],
      ['MACHINE TYPE', getNoteValue(parsedNotes.map, 'MACHINE TYPE') || '-'],
    ];
    const managementRows = [
      ['수량', getNoteValue(parsedNotes.map, '수량') || '-'],
      ['공제회담당', getNoteValue(parsedNotes.map, '공제회담당') || '-'],
      ['유지관리담당', getNoteValue(parsedNotes.map, '유지관리담당') || '-'],
      ['담당엔지니어', getNoteValue(parsedNotes.map, '담당엔지니어') || '-'],
      ['유지관리업체', getNoteValue(parsedNotes.map, '유지관리업체') || '-'],
      ['사용용도', getNoteValue(parsedNotes.map, '사용용도') || '-'],
      ['모/자 구분', getNoteValue(parsedNotes.map, '모/자 구분') || '-'],
      ['비고', getNoteValue(parsedNotes.map, '비고') || '-'],
    ];
    const dynamicMetaRows = [];
    const seenDynamicMetaKeys = new Set();
    (assetFieldLayout || []).forEach((fieldDefinition) => {
      if (!fieldDefinition || !fieldDefinition.is_active || fieldDefinition.storage_kind !== 'meta') return;
      const metaKey = String(fieldDefinition.meta_key || fieldDefinition.field_key || '').trim();
      if (!metaKey || structuredNoteLabelSet.has(metaKey) || seenDynamicMetaKeys.has(metaKey)) return;
      seenDynamicMetaKeys.add(metaKey);
      const value = getNoteValue(parsedNotes.map, metaKey);
      if (!value) return;
      dynamicMetaRows.push([fieldDefinition.label || metaKey, value]);
    });
    const metaRows = [
      ['관리번호', asset.asset_tag || '-'],
      [typeLabel, assetTypeLabelMap[asset.asset_type] || asset.asset_type || '-'],
      [categoryLabel, refName(refs.categories, asset.category_id)],
      [workGroupLabel, refName(refs.workGroups, asset.work_group_id)],
      [locationLabel, refName(refs.locations, asset.location_id)],
      ['유상 종료', formatDateKR(asset.contract_end_date)],
    ];
    const withFallback = (rows) => rows.map(([k, v]) => [k, v === null || v === undefined || String(v).trim() === '' ? '-' : v]);
    const summaryRowsView = withFallback(summaryRows);
    const lifecycleRowsView = withFallback(lifecycleRows);
    const operationRowsView = withFallback(operationRows);
    const specRowsView = withFallback(specRows);
    const managementRowsView = withFallback(managementRows);
    const dynamicMetaRowsView = withFallback(dynamicMetaRows);
    const memoText = String(asset.notes || '').trim();
    const createDetailRows = (rows) => {
      const body = document.createElement('div');
      body.className = 'section-body';
      rows.forEach(([k, v]) => {
        const item = document.createElement('div');
        item.className = 'detail-item';
        const label = document.createElement('div');
        label.className = 'detail-label';
        label.textContent = String(k ?? '-');
        const value = document.createElement('div');
        value.className = 'detail-value';
        value.textContent = String(v ?? '-');
        item.append(label, value);
        body.append(item);
      });
      return body;
    };
    const createSection = (title, rows) => {
      const section = document.createElement('section');
      section.className = 'report-section';
      const h4 = document.createElement('h4');
      h4.textContent = title;
      section.append(h4, createDetailRows(rows));
      return section;
    };
    const createMetaCard = (labelText, valueText) => {
      const card = document.createElement('article');
      card.className = 'meta-card';
      const label = document.createElement('div');
      label.className = 'meta-label';
      label.textContent = String(labelText ?? '-');
      const value = document.createElement('div');
      value.className = 'meta-value';
      value.textContent = String(valueText ?? '-');
      card.append(label, value);
      return card;
    };

    detailBody.replaceChildren();

    const head = document.createElement('section');
    head.className = 'report-head';
    const titleRow = document.createElement('div');
    titleRow.className = 'report-title-row';
    const reportTitle = document.createElement('h4');
    reportTitle.className = 'report-title';
    reportTitle.textContent = String(asset.name || '-');
    const statusChip = document.createElement('span');
    statusChip.className = `status-chip ${getAssetStatusBadgeClass(asset.status, refs.assetStatuses)}`.trim();
    statusChip.textContent = String(statusLabelMap[asset.status] || asset.status || '-');
    titleRow.append(reportTitle, statusChip);
    const metaWrap = document.createElement('div');
    metaWrap.className = 'report-meta report-meta-compact';
    metaRows.forEach(([k, v]) => metaWrap.append(createMetaCard(k, v)));
    head.append(titleRow, metaWrap);

    const scroll = document.createElement('div');
    scroll.className = 'report-scroll';
    const columns = document.createElement('div');
    columns.className = 'report-columns';
    const col1 = document.createElement('div');
    col1.className = 'report-col';
    col1.append(
      createSection('핵심 식별/분류', summaryRowsView),
      createSection('계약/수명주기', lifecycleRowsView),
      createSection('운영/설치 정보', operationRowsView)
    );
    const col2 = document.createElement('div');
    col2.className = 'report-col';
    col2.append(createSection('하드웨어/시스템 사양', specRowsView), createSection('관리/담당 정보', managementRowsView));
    if (dynamicMetaRowsView.length > 0) {
      col2.append(createSection('추가 정의 필드', dynamicMetaRowsView));
    }
    columns.append(col1, col2);
    scroll.append(columns);

    const memoSection = document.createElement('section');
    memoSection.className = 'report-section report-section-memo';
    const memoTitle = document.createElement('h4');
    memoTitle.textContent = '메모';
    const memoBody = document.createElement('div');
    memoBody.className = 'section-body';
    const memoValue = document.createElement('div');
    memoValue.className = 'detail-value detail-value-pre';
    memoValue.textContent = memoText || '-';
    memoBody.append(memoValue);
    memoSection.append(memoTitle, memoBody);

    detailBody.append(head, scroll, memoSection);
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
  detailCloseXBtn?.addEventListener('click', closeDetailModal);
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
        @page{size:A4 landscape;margin:5mm}
        html,body{width:100%;height:100%;overflow:hidden}
        body{font-family:Arial,sans-serif;padding:0;margin:0;color:#1a1f26;font-size:8.5px;line-height:1.15}
        #printRoot{transform-origin:top left}
        h1{font-size:11px;margin:0 0 4px}
        .report-head{border:1px solid #d6e2f1;border-radius:6px;padding:4px;background:#f6f9ff;margin-bottom:4px}
        .report-title-row{display:flex;justify-content:space-between;align-items:center;gap:10px}
        .report-title{margin:0;font-size:10px}
        .status-chip{display:inline-flex;border:1px solid #9dbde3;background:#e5f1ff;color:#123f6d;border-radius:999px;padding:1px 6px;font-size:8px;font-weight:700}
        .report-meta{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:3px;margin-top:4px}
        .meta-card{border:1px solid #d7e3f2;border-radius:5px;background:#fff;padding:3px}
        .meta-label{font-size:8px;color:#64758a}
        .meta-value{font-weight:700;margin-top:1px;font-size:8px;line-height:1.15}
        .meta-value-pre{white-space:pre-wrap;overflow-wrap:anywhere;word-break:keep-all}
        .meta-card-memo{grid-column:1 / -1}
        .report-scroll{max-height:none;overflow:visible}
        .report-columns{display:grid;grid-template-columns:1fr 1fr;gap:4px}
        .report-col{display:grid;gap:4px;align-content:start}
        .report-section{border:1px solid #d7e3f2;border-radius:6px;overflow:hidden;margin-bottom:0;break-inside:avoid;page-break-inside:avoid}
        .report-section h4{margin:0;padding:3px 5px;background:#f4f8ff;border-bottom:1px solid #dfe8f4;font-size:8px}
        .section-body{padding:4px}
        .detail-item{display:grid;grid-template-columns:72px 1fr;gap:4px;border-bottom:1px solid #ebeff5;padding:2px 0}
        .detail-label{color:#66798f;font-size:7.5px;line-height:1.1}
        .detail-value{font-weight:600;font-size:7.6px;line-height:1.1;overflow-wrap:anywhere}
        @media print{body{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
      </style>
      <script>
        (function () {
          function fitToOnePage() {
            var root = document.getElementById('printRoot');
            if (!root) return;
            root.style.transform = 'scale(1)';
            root.style.width = '100%';
            root.style.transformOrigin = 'top left';
            var maxW = window.innerWidth || 1120;
            var maxH = (window.innerHeight || 790) - 2;
            var w = root.scrollWidth || 1;
            var h = root.scrollHeight || 1;
            var scale = Math.min(1, maxW / w, maxH / h);
            root.style.transform = 'scale(' + scale + ')';
            root.style.width = (100 / scale) + '%';
            document.body.style.height = (h * scale) + 'px';
          }
          window.addEventListener('beforeprint', fitToOnePage);
          window.addEventListener('load', function () {
            setTimeout(fitToOnePage, 30);
            setTimeout(function () { window.focus(); window.print(); }, 140);
          });
        })();
      </script></head>
      <body><div id="printRoot"><h1>자산 상세정보</h1><div>${rows}</div></div></body></html>
    `);
    printWin.document.close();
  });

  const applyListContext = (context) => {
    const referenceCatalog = context?.reference_catalog || {};
    assetFieldLayout = Array.isArray(context?.field_layout) ? context.field_layout : [];
    refLabels = { ...refLabelDefaults, ...(referenceCatalog.labels || {}) };
    refs = {
      categories: referenceCatalog.categories || [],
      vendors: referenceCatalog.vendors || [],
      locations: referenceCatalog.locations || [],
      workGroups: referenceCatalog.work_groups || [],
      stockTypes: referenceCatalog.stock_types || [],
      assetTypes: referenceCatalog.asset_types || [],
      assetStatuses: referenceCatalog.asset_statuses || [],
      renewalCycles: referenceCatalog.renewal_cycles || [],
    };
    customRefItems = resolveCustomReferenceItemsFromListContext(referenceCatalog);
    if (customRefItems.category_class?.tab?.name) refLabels.category = customRefItems.category_class.tab.name;
    if (customRefItems.quantity_basis?.tab?.name) refLabels['stock-type'] = customRefItems.quantity_basis.tab.name;
    if (customRefItems.lease_type?.tab?.name) refLabels['renewal-cycle'] = customRefItems.lease_type.tab.name;
    if (customRefItems.internet_contact?.tab?.name) refLabels['internet-contact'] = customRefItems.internet_contact.tab.name;
    applyReferenceLabels();
    setIdOrCustomFilterOptions(categoryFilter, refs.categories, customRefItems.category_class?.items || [], refLabels.category || refLabelDefaults.category);
    setSelectOptions(vendorFilter, refs.vendors, refLabels.vendor || refLabelDefaults.vendor);
    setNameFilterOptions(ownershipRefFilter, (customRefItems.ownership?.items || []).map((row) => row.name), getOwnershipRefLabel());
    setNameFilterOptions(ownershipFilter, (customRefItems.asset_ownership?.items || []).map((row) => row.name), '자산소유');
    setSelectOptions(locationFilter, refs.locations, refLabels.location || refLabelDefaults.location);
    setSelectOptions(workGroupFilter, refs.workGroups, refLabels['work-group'] || refLabelDefaults['work-group']);
    setIdOrCustomFilterOptions(stockTypeFilter, refs.stockTypes, customRefItems.quantity_basis?.items || [], refLabels['stock-type'] || refLabelDefaults['stock-type']);
    setCodeOptions(typeFilter, refs.assetTypes, refLabels['asset-type'] || refLabelDefaults['asset-type'], (item) => item.name);
    setCodeOptions(statusFilter, refs.assetStatuses, refLabels['asset-status'] || refLabelDefaults['asset-status'], (item) => item.name);
    const customRows = (referenceCatalog.custom_tabs || []).map((tab) => ({ tab, items: Array.isArray(tab.items) ? tab.items : [] }));
    syncDynamicFilters(customRows, { order: referenceCatalog.group_order || [] });
  };

  const syncListContext = async () => {
    const context = await api('/api/v1/assets/create-context');
    applyListContext(context);
    hasLoadedContext = true;
  };

  const refreshRows = async () => {
    if (!hasLoadedContext) await syncListContext();
    if (isAllPageSizeMode()) {
      const batchSize = 200;
      let pageNo = 1;
      let total = 0;
      const merged = [];
      while (pageNo <= 200) {
        const result = await api(
          `/api/v1/assets/page?${queryString({ includePage: true, includeNoteFilters: true, page: pageNo, pageSize: batchSize, forcePage: true })}`
        );
        if (pageNo === 1) total = Number(result?.total || 0);
        const items = Array.isArray(result?.items) ? result.items : [];
        if (items.length === 0) break;
        merged.push(...items);
        if (merged.length >= total) break;
        pageNo += 1;
      }
      currentTotal = total || merged.length;
      render(merged);
      return;
    }

    const pageResult = await api(`/api/v1/assets/page?${queryString({ includePage: true, includeNoteFilters: true })}`);
    currentTotal = Number(pageResult?.total || 0);
    const items = Array.isArray(pageResult?.items) ? pageResult.items : [];
    if (currentTotal > 0 && items.length === 0 && currentPage > 1) {
      currentPage = Math.max(1, Math.ceil(currentTotal / Math.max(1, currentPageSize)));
      return refreshRows();
    }
    render(items);
  };

  const refresh = async ({ reloadContext = false } = {}) => {
    try {
      if (reloadContext || !hasLoadedContext) {
        await syncListContext();
      }
      await refreshRows();
      syncHeaderSortUI();
      updateFilterToggleLabel();
    } catch (e) {
      showToast(e.message, true);
    }
  };

  document.getElementById('refreshAssetsBtn')?.addEventListener('click', () => refresh({ reloadContext: true }));
  [typeFilter, statusFilter, categoryFilter, vendorFilter, ownershipRefFilter, ownershipFilter, locationFilter, workGroupFilter, stockTypeFilter]
    .forEach((el) =>
      el?.addEventListener('change', () => {
        currentPage = 1;
        refresh();
      })
    );
  sortBy?.addEventListener('change', () => {
    activeSortKey = sortBy.value || 'id';
    activeSortOrder = sortOrder?.value || 'desc';
    currentPage = 1;
    syncHeaderSortUI();
    refresh();
  });
  sortOrder?.addEventListener('change', () => {
    activeSortOrder = sortOrder.value || 'desc';
    if (!activeSortKey) activeSortKey = sortBy?.value || 'id';
    currentPage = 1;
    syncHeaderSortUI();
    refresh();
  });
  headerSortDefs.forEach(({ el, key }) => {
    if (!el) return;
    el.addEventListener('click', () => {
      if (activeSortKey === key) activeSortOrder = activeSortOrder === 'asc' ? 'desc' : 'asc';
      else {
        activeSortKey = key;
        activeSortOrder = 'asc';
      }
      currentPage = 1;
      syncHeaderSortUI();
      refresh();
    });
  });
  searchInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      currentPage = 1;
      refresh();
    }
  });
  filterToggleBtn?.addEventListener('click', () => {
    if (!advancedFiltersWrap) return;
    advancedFiltersWrap.classList.toggle('hidden');
    updateFilterToggleLabel();
  });
  filterResetBtn?.addEventListener('click', () => {
    if (searchInput) searchInput.value = '';
    [typeFilter, statusFilter, categoryFilter, vendorFilter, ownershipRefFilter, ownershipFilter, locationFilter, workGroupFilter, stockTypeFilter].forEach((el) => {
      if (el) el.value = '';
    });
    dynamicFilters.forEach((item) => {
      if (item?.el) item.el.value = '';
    });
    activeSortKey = 'id';
    activeSortOrder = 'desc';
    currentPage = 1;
    if (pageSizeSelect) {
      pageSizeSelect.value = '50';
      currentPageSize = 50;
    }
    syncHeaderSortUI();
    updateFilterToggleLabel();
    refresh();
  });
  pageSizeSelect?.addEventListener('change', () => {
    currentPageSize = Number(pageSizeSelect.value || 50) || 50;
    currentPage = 1;
    refresh();
  });
  pagePrevBtn?.addEventListener('click', () => {
    if (currentPage <= 1) return;
    currentPage -= 1;
    refresh();
  });
  pageNextBtn?.addEventListener('click', () => {
    const totalPage = Math.max(1, Math.ceil(currentTotal / Math.max(1, currentPageSize)));
    if (currentPage >= totalPage) return;
    currentPage += 1;
    refresh();
  });

  exportBtn?.addEventListener('click', (e) => {
    e.preventDefault();
    window.location.href = `/api/v1/assets/export-excel?${queryString({ includePage: false, includeNoteFilters: true })}`;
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
  editCloseBtn?.addEventListener('click', closeEditModal);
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
      const fixedAssetNumber = toNullable(fd.get('fixed_asset_number'));
      const managementNumber = toNullable(fd.get('asset_tag'));
      const resolvedAssetTag = managementNumber || fixedAssetNumber;
      if (!resolvedAssetTag) throw new Error('관리번호 또는 고정자산번호를 입력하세요.');
      const resolvedAssetType = toNullable(fd.get('asset_type'));
      let resolvedName = toNullable(fd.get('name'));
      if (!resolvedName && String(resolvedAssetType || '').toLowerCase() === 'pc') resolvedName = 'PC';
      if (!resolvedName) throw new Error('자산명을 입력하세요.');

      const noteParts = [];
      const assetMeta = {};
      const appendMeta = (key, value) => {
        const k = String(key || '').trim();
        const v = String(value || '').trim();
        if (!k || !v) return;
        assetMeta[k] = v;
      };
      Object.entries(editNoteFieldMap).forEach(([fieldName, label]) => {
        const value = toNullable(fd.get(fieldName));
        if (value) {
          const normalized = String(value).trim();
          noteParts.push(`${label}: ${normalized}`);
          appendMeta(label, normalized);
        }
      });
      const internetContactRef = toNullable(fd.get('internet_contact_ref'));
      if (internetContactRef) {
        const normalized = String(internetContactRef).trim();
        noteParts.push(`인터넷접점대상여부: ${normalized}`);
        appendMeta('인터넷접점대상여부', normalized);
      }
      const ownershipRef = toNullable(fd.get('ownership_ref'));
      if (ownershipRef) {
        const normalized = String(ownershipRef).trim();
        noteParts.push(`자산소유권: ${normalized}`);
        appendMeta('자산소유권', normalized);
      }

      const rawCategory = String(fd.get('category_id') || '').trim();
      let resolvedCategoryId = null;
      if (rawCategory.startsWith('custom:')) {
        const customName = rawCategory.slice('custom:'.length).trim();
        if (customName) {
          noteParts.push(`자산분류: ${customName}`);
          appendMeta('자산분류', customName);
        }
      } else {
        resolvedCategoryId = toNullableNumber(rawCategory);
      }
      const rawStockType = String(fd.get('stock_type_id') || '').trim();
      let resolvedStockTypeId = null;
      if (rawStockType.startsWith('custom:')) {
        const customName = rawStockType.slice('custom:'.length).trim();
        if (customName) {
          noteParts.push(`수량기준: ${customName}`);
          appendMeta('수량기준', customName);
        }
      } else {
        resolvedStockTypeId = toNullableNumber(rawStockType);
      }
      const rawRenewalCycle = String(fd.get('renewal_cycle') || '').trim();
      const knownRenewalCycles = new Set((refs.renewalCycles || []).map((row) => String(row.name || '').trim()).filter(Boolean));
      let resolvedRenewalCycle = null;
      const isCustomRenewalCycle = rawRenewalCycle.startsWith('custom:') || (rawRenewalCycle && !knownRenewalCycles.has(rawRenewalCycle));
      if (isCustomRenewalCycle) {
        const customName = rawRenewalCycle.startsWith('custom:') ? rawRenewalCycle.slice('custom:'.length).trim() : rawRenewalCycle;
        if (customName) {
          noteParts.push(`임차: ${customName}`);
          appendMeta('임차', customName);
        }
      } else {
        resolvedRenewalCycle = toNullable(rawRenewalCycle);
        if (resolvedRenewalCycle) {
          const normalized = String(resolvedRenewalCycle).trim();
          noteParts.push(`임차: ${normalized}`);
          appendMeta('임차', normalized);
        }
      }
      const notesInput = toNullable(fd.get('notes_input'));
      if (notesInput) {
        const rawNotes = String(editState.rawNotes || '').trim();
        const baseline = String(editState.notesInputBaseline || '').trim();
        const normalizedInput = String(notesInput).trim();
        const rawHasMemoKey = /(^|\|)\s*(메모|추가메모)\s*[:：]/.test(rawNotes);
        const unchangedRawFallback = baseline && baseline === rawNotes && normalizedInput === baseline && !rawHasMemoKey;
        if (!unchangedRawFallback) {
          noteParts.push(`메모: ${normalizedInput}`);
          appendMeta('메모', normalizedInput);
        }
      }

      const previousParsed = parseStructuredNotes({ notes: editState.rawNotes, asset_meta: editState.assetMeta || null });
      Object.entries(previousParsed.map).forEach(([k, v]) => {
        if (assetMeta[k]) return;
        if (structuredNoteLabelSet.has(k)) {
          appendMeta(k, v);
          return;
        }
        noteParts.push(`${k}: ${v}`);
        appendMeta(k, v);
      });
      previousParsed.free.forEach((line) => noteParts.push(line));

      const payload = {
        asset_tag: resolvedAssetTag,
        fixed_asset_number: fixedAssetNumber,
        name: resolvedName,
        asset_type: resolvedAssetType,
        asset_ownership: toNullable(fd.get('asset_ownership')),
        ownership_name: ownershipRef,
        hostname: toNullable(fd.get('hostname')),
        operating_ip: toNullable(fd.get('operating_ip')),
        other_ip: toNullable(fd.get('other_ip')),
        manufacturer: toNullable(fd.get('manufacturer')),
        maintenance_company: toNullable(fd.get('maintenance_company')),
        status: toNullable(fd.get('status')),
        category_id: resolvedCategoryId,
        vendor_id: toNullableNumber(fd.get('vendor_id')),
        location_id: toNullableNumber(fd.get('location_id')),
        work_group_id: toNullableNumber(fd.get('work_group_id')),
        stock_type_id: resolvedStockTypeId,
        serial_number: toNullable(fd.get('serial_number')),
        model_number: toNullable(fd.get('model_number')),
        license_plan: toNullable(fd.get('sw_version')),
        renewal_cycle: resolvedRenewalCycle,
        purchase_date: toNullable(fd.get('purchase_date')),
        purchase_cost: toNullableNumber(fd.get('purchase_cost')),
        warranty_expiry: toNullable(fd.get('warranty_expiry')),
        contract_start_date: toNullable(fd.get('contract_start_date')),
        contract_end_date: toNullable(fd.get('contract_end_date')),
        notes: noteParts.length ? noteParts.join(' | ') : null,
        asset_meta: Object.keys(assetMeta).length ? assetMeta : null,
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
          historyBody.replaceChildren();
          const eventTypeLabelMap = {
            update: '수정',
            memo_update: '메모',
            assign: '반출',
            checkin: '반납',
          };
          const formatHistoryValue = (value) => {
            if (value === null || value === undefined || value === '') return '-';
            if (typeof value !== 'object') return String(value);
            const entries = Object.entries(value)
              .map(([key, entryValue]) => {
                if (entryValue === null || entryValue === undefined || entryValue === '') return `${key}: -`;
                if (typeof entryValue === 'object') {
                  try {
                    return `${key}: ${JSON.stringify(entryValue)}`;
                  } catch {
                    return `${key}: [object]`;
                  }
                }
                return `${key}: ${entryValue}`;
              })
              .filter(Boolean);
            return entries.length ? entries.join(', ') : '-';
          };
          const makeCell = (text) => {
            const td = document.createElement('td');
            td.textContent = text;
            return td;
          };
          for (const row of history) {
            const tr = document.createElement('tr');
            tr.append(makeCell(formatDateTimeKR(row.changed_at)));
            const summaryMeta = [eventTypeLabelMap[row.event_type] || row.event_type || '', row.changed_by || '']
              .filter(Boolean)
              .join(' · ');
            tr.append(makeCell(summaryMeta ? `${row.changed_summary || '-'} (${summaryMeta})` : row.changed_summary || '-'));
            const detailTd = document.createElement('td');
            if (row.comment) {
              const commentLine = document.createElement('div');
              commentLine.textContent = `메모: ${row.comment}`;
              detailTd.append(commentLine);
              detailTd.append(document.createElement('br'));
            }
            const detailRows = Object.values(row.changes || {});
            if (!detailRows.length) {
              if (!row.comment) detailTd.textContent = '-';
            } else {
              detailRows.forEach((change, idx) => {
                const line = document.createElement('div');
                line.textContent = `${change.label}: ${formatHistoryValue(change.from)} → ${formatHistoryValue(change.to)}`;
                detailTd.append(line);
                if (idx < detailRows.length - 1) detailTd.append(document.createElement('br'));
              });
            }
            tr.append(detailTd);
            historyBody.append(tr);
          }
          if (!history.length) {
            const tr = document.createElement('tr');
            const td = document.createElement('td');
            td.colSpan = 3;
            td.className = 'page-sub';
            td.textContent = '변경 이력이 없습니다.';
            tr.append(td);
            historyBody.append(tr);
          }
          historyModal?.classList.remove('hidden');
        } else if (action === 'delete') {
          const confirmed = await openConfirmModal('해당 자산을 삭제할까요?', '삭제');
          if (!confirmed) return;
          await api(`/api/v1/assets/${id}`, { method: 'DELETE' });
          showToast('자산이 삭제되었습니다');
          await refresh();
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

  window.addEventListener('focus', () => refresh({ reloadContext: true }));
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') refresh({ reloadContext: true });
  });

  refresh({ reloadContext: true });
}
