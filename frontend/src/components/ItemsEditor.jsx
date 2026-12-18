import { useState } from "react";

const PRESET_ITEMS = ["blankets", "winter_coats", "gloves", "socks", "sweaters"];

export function ItemsEditor({ items, onChange, addLabel = "+ Add item" }) {
  const [newItemName, setNewItemName] = useState("blankets");
  const [newItemQty, setNewItemQty] = useState(10);

  const handleAdd = (e) => {
    e.preventDefault();
    const key = newItemName.trim().toLowerCase().replaceAll(" ", "_");
    const qty = Number.parseInt(newItemQty, 10);
    if (!key || Number.isNaN(qty) || qty < 1) return;

    onChange({
      ...items,
      [key]: (items[key] || 0) + qty,
    });
    setNewItemQty(10);
  };

  const handleRemove = (key) => {
    const next = { ...items };
    delete next[key];
    onChange(next);
  };

  return (
    <div className="items-editor">
      <div className="items-row">
        <input
          type="text"
          list="winter-item-presets"
          value={newItemName}
          onChange={(e) => setNewItemName(e.target.value)}
          placeholder="Item (e.g. blankets)"
          aria-label="Item name"
        />
        <datalist id="winter-item-presets">
          {PRESET_ITEMS.map((item) => (
            <option key={item} value={item} />
          ))}
        </datalist>
        <input
          type="number"
          min="1"
          max="10000"
          value={newItemQty}
          onChange={(e) => setNewItemQty(e.target.value)}
          aria-label="Quantity"
          className="qty-input"
        />
        <button type="button" className="btn btn-secondary" onClick={handleAdd}>
          {addLabel}
        </button>
      </div>

      {Object.keys(items).length > 0 && (
        <div className="item-tags">
          {Object.entries(items).map(([key, qty]) => (
            <span key={key} className="item-pill editable-pill">
              <strong>{qty}×</strong> {key.replaceAll("_", " ")}
              <button
                type="button"
                className="pill-remove"
                onClick={() => handleRemove(key)}
                aria-label={`Remove ${key}`}
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
