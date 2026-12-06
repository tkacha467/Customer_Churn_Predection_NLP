import { useState, useEffect, useCallback, useMemo } from 'react';
import { usePortalSession } from '../PortalSessionContext';
import { apiFetch } from '../../../lib/api';
import {
  AdminCard,
  AdminButton,
  AdminInput,
  AdminNotification,
} from '../../admin/common';
import {
  PlusIcon,
  SaveIcon,
  CloseIcon,
} from '../PortalIcons';

const ASPECT_ICONS = ['✨', '☕', '🍽️', '🥐', '😋', '😊', '🧼', '🛋️', '💪', '🏋️', '🦷', '👗', '🏨', '💻', '👍'];

/**
 * Product A Client Content Management (Phase 1 & Phase 6)
 * Simple non-technical manager for business offerings (dishes, drinks, products, services)
 * and customer-facing review highlights/aspects.
 * Zero access to centralized Vraja AI template themes, colors, fonts, layouts, logos, or cover design.
 */
export function ProductAReviewContent({ businessId: propBusinessId }) {
  const { activeTenant, handleSessionExpired } = usePortalSession();
  const businessId = propBusinessId || activeTenant?.id || 'default_business';

  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [readOnly, setReadOnly] = useState(false);
  const [statusNotice, setStatusNotice] = useState({ type: '', text: '' });

  // Content profile metadata adapted to client category
  const [categoryName, setCategoryName] = useState('Business');
  const [categoryIcon, setCategoryIcon] = useState('✨');
  const [itemSectionLabel, setItemSectionLabel] = useState('Products & Services');
  const [itemSingular, setItemSingular] = useState('Product / Service');
  const [itemPlaceholder, setItemPlaceholder] = useState('e.g. Signature Coffee');
  const [defaultGroups, setDefaultGroups] = useState(['Featured', 'Services']);

  // Offerings & Aspects state
  const [items, setItems] = useState([]);
  const [aspects, setAspects] = useState([]);
  const [searchTerm, setSearchTerm] = useState('');

  // Add Item Form
  const [newItemName, setNewItemName] = useState('');
  const [newItemGroup, setNewItemGroup] = useState('');
  const [newItemDesc, setNewItemDesc] = useState('');
  const [editingItemId, setEditingItemId] = useState(null);

  // Add Aspect Form
  const [newAspectLabel, setNewAspectLabel] = useState('');
  const [newAspectDesc, setNewAspectDesc] = useState('');
  const [newAspectIcon, setNewAspectIcon] = useState('✨');
  const [editingAspectId, setEditingAspectId] = useState(null);

  const showNotice = useCallback((type, text) => {
    setStatusNotice({ type, text });
    if (type === 'success') {
      setTimeout(() => {
        setStatusNotice((prev) => (prev.text === text ? { type: '', text: '' } : prev));
      }, 4500);
    }
  }, []);

  const loadContent = useCallback(async () => {
    setIsLoading(true);
    setStatusNotice({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/review-content`);
      if (res.status === 401) {
        handleSessionExpired?.();
        return;
      }
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || 'Could not load business content.');
      }
      setCategoryName(data.category_name || 'Business');
      setCategoryIcon(data.category_icon || '✨');
      setItemSectionLabel(data.item_section_label || 'Products & Services');
      setItemSingular(data.item_singular || 'Product / Service');
      setItemPlaceholder(data.item_placeholder || 'Add item or service name');
      const groups = Array.isArray(data.default_groups) && data.default_groups.length > 0 ? data.default_groups : ['Featured', 'Services'];
      setDefaultGroups(groups);
      setNewItemGroup(groups[0]);
      setItems(Array.isArray(data.items) ? data.items : []);
      setAspects(Array.isArray(data.aspects) ? data.aspects : []);
      setReadOnly(Boolean(data.read_only));
    } catch (err) {
      showNotice('error', err.message || 'Failed to load business review content.');
    } finally {
      setIsLoading(false);
    }
  }, [businessId, handleSessionExpired, showNotice]);

  useEffect(() => {
    loadContent();
  }, [loadContent]);

  const persistContent = async (nextItems, nextAspects, successMsg = 'Saved business content changes.') => {
    if (readOnly) return;
    setIsSaving(true);
    setStatusNotice({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/review-content`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          items: nextItems.map((it, idx) => ({
            id: it.id,
            name: it.name,
            category_group: it.category_group || 'Featured',
            description: it.description || '',
            enabled: Boolean(it.enabled),
            sort_order: idx,
          })),
          aspects: nextAspects.map((a, idx) => ({
            id: a.id,
            label: a.label,
            description: a.description || '',
            icon: a.icon || '✨',
            enabled: Boolean(a.enabled),
            sort_order: idx,
          })),
        }),
      });
      if (res.status === 401) {
        handleSessionExpired?.();
        return;
      }
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'Could not save content.');
      if (data.content) {
        setItems(data.content.items || nextItems);
        setAspects(data.content.aspects || nextAspects);
      }
      showNotice('success', successMsg);
    } catch (err) {
      showNotice('error', err.message || 'Failed to save changes.');
    } finally {
      setIsSaving(false);
    }
  };

  // ── Offerings CRUD ──
  const handleAddItem = (e) => {
    e.preventDefault();
    const clean = newItemName.trim();
    if (!clean || readOnly) return;
    const newEntry = {
      id: `item_${Date.now()}`,
      name: clean,
      category_group: newItemGroup || defaultGroups[0] || 'Featured',
      description: newItemDesc.trim(),
      enabled: true,
      sort_order: items.length,
    };
    const next = [...items, newEntry];
    setItems(next);
    setNewItemName('');
    setNewItemDesc('');
    persistContent(next, aspects, `Added "${clean}" to your ${itemSectionLabel}.`);
  };

  const handleToggleItem = (id) => {
    if (readOnly) return;
    const next = items.map((it) => (it.id === id ? { ...it, enabled: !it.enabled } : it));
    setItems(next);
    persistContent(next, aspects, 'Updated item visibility.');
  };

  const handleDeleteItem = (id) => {
    if (readOnly) return;
    const next = items.filter((it) => it.id !== id);
    setItems(next);
    persistContent(next, aspects, 'Removed item from active list.');
  };

  const handleSaveItemEdit = (id, updates) => {
    if (readOnly) return;
    const next = items.map((it) => (it.id === id ? { ...it, ...updates } : it));
    setItems(next);
    setEditingItemId(null);
    persistContent(next, aspects, 'Updated item details.');
  };

  // ── Review Aspects CRUD ──
  const handleAddAspect = (e) => {
    e.preventDefault();
    const clean = newAspectLabel.trim();
    if (!clean || readOnly) return;
    if (aspects.some((a) => a.label.toLowerCase() === clean.toLowerCase())) {
      showNotice('error', `Review highlight "${clean}" already exists.`);
      return;
    }
    const newEntry = {
      id: `asp_${Date.now()}`,
      label: clean,
      description: newAspectDesc.trim(),
      icon: newAspectIcon || '✨',
      enabled: true,
      sort_order: aspects.length,
    };
    const next = [...aspects, newEntry];
    setAspects(next);
    setNewAspectLabel('');
    setNewAspectDesc('');
    persistContent(items, next, `Added custom review aspect "${clean}".`);
  };

  const handleToggleAspect = (id) => {
    if (readOnly) return;
    const next = aspects.map((a) => (a.id === id ? { ...a, enabled: !a.enabled } : a));
    setAspects(next);
    persistContent(items, next, 'Updated aspect visibility.');
  };

  const handleMoveAspect = (index, delta) => {
    if (readOnly) return;
    const target = index + delta;
    if (target < 0 || target >= aspects.length) return;
    const next = [...aspects];
    const [moved] = next.splice(index, 1);
    next.splice(target, 0, moved);
    setAspects(next);
    persistContent(items, next, 'Updated review aspect display order.');
  };

  const handleDeleteAspect = (id) => {
    if (readOnly) return;
    const next = aspects.filter((a) => a.id !== id);
    setAspects(next);
    persistContent(items, next, 'Removed review highlight.');
  };

  const handleSaveAspectEdit = (id, updates) => {
    if (readOnly) return;
    const next = aspects.map((a) => (a.id === id ? { ...a, ...updates } : a));
    setAspects(next);
    setEditingAspectId(null);
    persistContent(items, next, 'Updated aspect name and description.');
  };

  const filteredItems = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (it) =>
        it.name.toLowerCase().includes(q) ||
        (it.description || '').toLowerCase().includes(q) ||
        (it.category_group || '').toLowerCase().includes(q)
    );
  }, [items, searchTerm]);

  const filteredAspects = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    if (!q) return aspects;
    return aspects.filter(
      (a) =>
        a.label.toLowerCase().includes(q) ||
        (a.description || '').toLowerCase().includes(q)
    );
  }, [aspects, searchTerm]);

  if (isLoading) {
    return (
      <div className="vraja-portal-view-container" data-testid="review-content-loading">
        <p style={{ color: '#718078', padding: '32px 0' }}>Loading business offerings and review highlights…</p>
      </div>
    );
  }

  return (
    <div className="vraja-portal-view-container" data-testid="review-content-root">
      <div className="vraja-view-header">
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '12px' }}>
          <div>
            <h1 className="vraja-view-title">
              {categoryIcon} Business Offerings & Review Highlights
            </h1>
            <p className="vraja-view-subtitle">
              Keep your {categoryName} menu, products, services, and customer review highlights up to date. Visual design and templates remain centrally managed by VRAJA AI.
            </p>
          </div>
          <div style={{ minWidth: '240px' }}>
            <AdminInput
              id="content-search-input"
              data-testid="content-search-input"
              placeholder="Search items or highlights..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </div>
        </div>
      </div>

      {statusNotice.text && (
        <div style={{ marginBottom: '16px' }}>
          <AdminNotification type={statusNotice.type} message={statusNotice.text} />
        </div>
      )}

      {readOnly && (
        <div style={{ marginBottom: '16px' }}>
          <AdminNotification type="info" message="Staff view is read-only. Only the business owner can update items and highlights." />
        </div>
      )}

      <div style={{ display: 'flex', flexDirection: 'column', gap: '22px' }}>
        {/* SECTION 1: Category-Adapted Offerings / Dishes / Services */}
        <AdminCard
          title={itemSectionLabel}
          subtitle={`Manage active ${itemSingular.toLowerCase()} offerings shown alongside customer review suggestions.`}
        >
          {!readOnly && (
            <form
              onSubmit={handleAddItem}
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
                gap: '10px',
                alignItems: 'end',
                paddingBottom: '16px',
                borderBottom: '1px solid #E3E8E3',
                marginBottom: '16px',
              }}
            >
              <AdminInput
                id="add-item-name"
                data-testid="add-item-name"
                label={`Add New ${itemSingular}`}
                placeholder={itemPlaceholder}
                value={newItemName}
                onChange={(e) => setNewItemName(e.target.value)}
                required
              />
              <div className="vraja-form-group">
                <label className="vraja-form-label" htmlFor="add-item-group">Group</label>
                <select
                  id="add-item-group"
                  className="vraja-select"
                  value={newItemGroup}
                  onChange={(e) => setNewItemGroup(e.target.value)}
                >
                  {defaultGroups.map((g) => (
                    <option key={g} value={g}>{g}</option>
                  ))}
                </select>
              </div>
              <AdminInput
                id="add-item-desc"
                data-testid="add-item-desc"
                label="Short Description (Optional)"
                placeholder="Brief customer-friendly note"
                value={newItemDesc}
                onChange={(e) => setNewItemDesc(e.target.value)}
              />
              <AdminButton
                type="submit"
                variant="primary"
                disabled={isSaving || !newItemName.trim()}
                icon={<PlusIcon size={14} />}
                data-testid="add-item-submit-btn"
              >
                Add Item
              </AdminButton>
            </form>
          )}

          {filteredItems.length === 0 ? (
            <p style={{ color: '#718078', fontSize: '13.5px', margin: 0 }}>
              No offerings match your filter yet. Add your products, dishes, or services above.
            </p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              {filteredItems.map((item) => {
                const isEditing = editingItemId === item.id;
                return (
                  <ContentItemRow
                    key={item.id}
                    item={item}
                    groups={defaultGroups}
                    isEditing={isEditing}
                    readOnly={readOnly}
                    disabled={isSaving}
                    onStartEdit={() => setEditingItemId(item.id)}
                    onCancelEdit={() => setEditingItemId(null)}
                    onSaveEdit={(updates) => handleSaveItemEdit(item.id, updates)}
                    onToggle={() => handleToggleItem(item.id)}
                    onDelete={() => handleDeleteItem(item.id)}
                  />
                );
              })}
            </div>
          )}
        </AdminCard>

        {/* SECTION 2: Customer Review Highlights & Aspects */}
        <AdminCard
          title="Customer Review Highlights & Aspects"
          subtitle="Choose which aspects guests can tap on the review page, adjust their display order, or add custom ones."
        >
          {!readOnly && (
            <form
              onSubmit={handleAddAspect}
              style={{
                display: 'grid',
                gridTemplateColumns: '80px 1fr 1.2fr auto',
                gap: '10px',
                alignItems: 'end',
                paddingBottom: '16px',
                borderBottom: '1px solid #E3E8E3',
                marginBottom: '16px',
              }}
            >
              <div className="vraja-form-group">
                <label className="vraja-form-label" htmlFor="add-aspect-icon">Icon</label>
                <select
                  id="add-aspect-icon"
                  className="vraja-select"
                  value={newAspectIcon}
                  onChange={(e) => setNewAspectIcon(e.target.value)}
                >
                  {ASPECT_ICONS.map((ic) => (
                    <option key={ic} value={ic}>{ic}</option>
                  ))}
                </select>
              </div>
              <AdminInput
                id="add-aspect-label"
                data-testid="add-aspect-label"
                label="New Review Highlight / Aspect"
                placeholder="e.g. Pour-Over Coffee"
                value={newAspectLabel}
                onChange={(e) => setNewAspectLabel(e.target.value)}
                required
              />
              <AdminInput
                id="add-aspect-desc"
                data-testid="add-aspect-desc"
                label="Description (Optional)"
                placeholder="Shown in your management list"
                value={newAspectDesc}
                onChange={(e) => setNewAspectDesc(e.target.value)}
              />
              <AdminButton
                type="submit"
                variant="primary"
                disabled={isSaving || !newAspectLabel.trim()}
                icon={<PlusIcon size={14} />}
                data-testid="add-aspect-submit-btn"
              >
                Add Highlight
              </AdminButton>
            </form>
          )}

          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
            {filteredAspects.map((asp) => {
              const realIdx = aspects.findIndex((item) => item.id === asp.id);
              const safeIdx = realIdx >= 0 ? realIdx : 0;
              return (
                <AspectItemRow
                  key={asp.id}
                  aspect={asp}
                  index={safeIdx}
                  total={aspects.length}
                  isEditing={editingAspectId === asp.id}
                  readOnly={readOnly}
                  disabled={isSaving}
                  onStartEdit={() => setEditingAspectId(asp.id)}
                  onCancelEdit={() => setEditingAspectId(null)}
                  onSaveEdit={(updates) => handleSaveAspectEdit(asp.id, updates)}
                  onToggle={() => handleToggleAspect(asp.id)}
                  onMoveUp={() => handleMoveAspect(safeIdx, -1)}
                  onMoveDown={() => handleMoveAspect(safeIdx, 1)}
                  onDelete={() => handleDeleteAspect(asp.id)}
                />
              );
            })}
          </div>

          {!readOnly && (
            <div style={{ marginTop: '18px', paddingTop: '14px', borderTop: '1px solid #E3E8E3', display: 'flex', justifyContent: 'flex-end' }}>
              <AdminButton
                type="button"
                variant="primary"
                disabled={isSaving}
                icon={<SaveIcon size={14} />}
                onClick={() => persistContent(items, aspects, 'All business offerings and review highlights saved.')}
                data-testid="save-all-content-btn"
              >
                {isSaving ? 'Saving…' : 'Save All Changes'}
              </AdminButton>
            </div>
          )}
        </AdminCard>
      </div>
    </div>
  );
}

function ContentItemRow({
  item,
  groups,
  isEditing,
  readOnly,
  disabled,
  onStartEdit,
  onCancelEdit,
  onSaveEdit,
  onToggle,
  onDelete,
}) {
  const [name, setName] = useState(item.name);
  const [group, setGroup] = useState(item.category_group || groups[0] || 'Featured');
  const [desc, setDesc] = useState(item.description || '');

  useEffect(() => {
    setName(item.name);
    setGroup(item.category_group || groups[0] || 'Featured');
    setDesc(item.description || '');
  }, [item, groups]);

  return (
    <div
      data-testid={`content-item-row-${item.id}`}
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: '12px',
        padding: '12px 14px',
        borderRadius: '10px',
        border: '1px solid #D9E2DB',
        backgroundColor: item.enabled ? '#FFFFFF' : '#F8FAFC',
        opacity: item.enabled ? 1 : 0.7,
        flexWrap: 'wrap',
      }}
    >
      {isEditing ? (
        <div style={{ display: 'flex', gap: '8px', flex: 1, flexWrap: 'wrap', alignItems: 'center' }}>
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            aria-label="Edit item name"
            data-testid={`edit-item-name-${item.id}`}
            style={{ padding: '6px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', minWidth: '170px' }}
          />
          <select
            value={group}
            onChange={(e) => setGroup(e.target.value)}
            style={{ padding: '6px 10px', borderRadius: '6px', border: '1px solid #CBD5E1' }}
          >
            {groups.map((g) => <option key={g} value={g}>{g}</option>)}
          </select>
          <input
            type="text"
            value={desc}
            onChange={(e) => setDesc(e.target.value)}
            placeholder="Description"
            style={{ padding: '6px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', flex: 1, minWidth: '180px' }}
          />
          <AdminButton
            type="button"
            size="sm"
            variant="primary"
            disabled={!name.trim() || disabled}
            onClick={() => onSaveEdit({ name: name.trim(), category_group: group, description: desc.trim() })}
            data-testid={`save-item-edit-${item.id}`}
          >
            Save
          </AdminButton>
          <AdminButton type="button" size="sm" variant="outline" onClick={onCancelEdit}>Cancel</AdminButton>
        </div>
      ) : (
        <>
          <div style={{ flex: 1, minWidth: '200px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <strong style={{ fontSize: '14px', color: '#1E293B' }}>{item.name}</strong>
              <span style={{ fontSize: '11px', fontWeight: 700, padding: '2px 8px', borderRadius: '9999px', backgroundColor: '#EEF2EF', color: '#174D3A' }}>
                {item.category_group}
              </span>
              {!item.enabled && (
                <span style={{ fontSize: '11px', color: '#B45309', fontWeight: 600 }}>Disabled</span>
              )}
            </div>
            {item.description && (
              <div style={{ fontSize: '12.5px', color: '#64748B', marginTop: '2px' }}>{item.description}</div>
            )}
          </div>
          {!readOnly && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '5px', fontSize: '12px', cursor: 'pointer', color: '#334155' }}>
                <input
                  type="checkbox"
                  checked={Boolean(item.enabled)}
                  onChange={onToggle}
                  disabled={disabled}
                  data-testid={`toggle-item-${item.id}`}
                />
                <span>{item.enabled ? 'Enabled' : 'Disabled'}</span>
              </label>
              <AdminButton type="button" size="sm" variant="outline" onClick={onStartEdit} disabled={disabled} data-testid={`edit-item-btn-${item.id}`}>
                Edit
              </AdminButton>
              <AdminButton type="button" size="sm" variant="outline" onClick={onDelete} disabled={disabled} data-testid={`delete-item-btn-${item.id}`} aria-label={`Delete ${item.name}`}>
                <CloseIcon size={13} />
              </AdminButton>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function AspectItemRow({
  aspect,
  index,
  total,
  isEditing,
  readOnly,
  disabled,
  onStartEdit,
  onCancelEdit,
  onSaveEdit,
  onToggle,
  onMoveUp,
  onMoveDown,
  onDelete,
}) {
  const [label, setLabel] = useState(aspect.label);
  const [desc, setDesc] = useState(aspect.description || '');

  useEffect(() => {
    setLabel(aspect.label);
    setDesc(aspect.description || '');
  }, [aspect]);

  return (
    <div
      data-testid={`aspect-row-${aspect.id}`}
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: '12px',
        padding: '10px 14px',
        borderRadius: '10px',
        border: '1px solid #D9E2DB',
        backgroundColor: aspect.enabled ? '#FFFFFF' : '#F8FAFC',
        opacity: aspect.enabled ? 1 : 0.7,
        flexWrap: 'wrap',
      }}
    >
      {isEditing ? (
        <div style={{ display: 'flex', gap: '8px', flex: 1, flexWrap: 'wrap', alignItems: 'center' }}>
          <input
            type="text"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            aria-label="Edit aspect label"
            data-testid={`edit-aspect-label-${aspect.id}`}
            style={{ padding: '6px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', minWidth: '170px' }}
          />
          <input
            type="text"
            value={desc}
            onChange={(e) => setDesc(e.target.value)}
            placeholder="Description"
            style={{ padding: '6px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', flex: 1, minWidth: '180px' }}
          />
          <AdminButton
            type="button"
            size="sm"
            variant="primary"
            disabled={!label.trim() || disabled}
            onClick={() => onSaveEdit({ label: label.trim(), description: desc.trim() })}
            data-testid={`save-aspect-edit-${aspect.id}`}
          >
            Save
          </AdminButton>
          <AdminButton type="button" size="sm" variant="outline" onClick={onCancelEdit}>Cancel</AdminButton>
        </div>
      ) : (
        <>
          <div style={{ flex: 1, minWidth: '200px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <span>{aspect.icon || '✨'}</span>
              <strong style={{ fontSize: '14px', color: '#1E293B' }}>{aspect.label}</strong>
              {!aspect.enabled && (
                <span style={{ fontSize: '11px', color: '#B45309', fontWeight: 600 }}>Hidden from customers</span>
              )}
            </div>
            {aspect.description && (
              <div style={{ fontSize: '12px', color: '#64748B', marginTop: '2px', marginLeft: '24px' }}>{aspect.description}</div>
            )}
          </div>
          {!readOnly && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
              <button
                type="button"
                onClick={onMoveUp}
                disabled={disabled || index === 0}
                title="Move Up"
                style={{ border: '1px solid #CBD5E1', borderRadius: '6px', padding: '4px 8px', background: '#FFF', cursor: index === 0 ? 'default' : 'pointer' }}
              >
                ↑
              </button>
              <button
                type="button"
                onClick={onMoveDown}
                disabled={disabled || index === total - 1}
                title="Move Down"
                style={{ border: '1px solid #CBD5E1', borderRadius: '6px', padding: '4px 8px', background: '#FFF', cursor: index === total - 1 ? 'default' : 'pointer' }}
              >
                ↓
              </button>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '5px', fontSize: '12px', cursor: 'pointer', color: '#334155', marginLeft: '4px' }}>
                <input
                  type="checkbox"
                  checked={Boolean(aspect.enabled)}
                  onChange={onToggle}
                  disabled={disabled}
                  data-testid={`toggle-aspect-${aspect.id}`}
                />
                <span>{aspect.enabled ? 'Enabled' : 'Disabled'}</span>
              </label>
              <AdminButton type="button" size="sm" variant="outline" onClick={onStartEdit} disabled={disabled} data-testid={`edit-aspect-btn-${aspect.id}`}>
                Edit
              </AdminButton>
              <AdminButton type="button" size="sm" variant="outline" onClick={onDelete} disabled={disabled} data-testid={`delete-aspect-btn-${aspect.id}`} aria-label={`Delete ${aspect.label}`}>
                <CloseIcon size={13} />
              </AdminButton>
            </div>
          )}
        </>
      )}
    </div>
  );
}

export default ProductAReviewContent;
