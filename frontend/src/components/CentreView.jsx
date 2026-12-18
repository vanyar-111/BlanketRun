import { useEffect, useState } from "react";
import { ItemsEditor } from "./ItemsEditor";
import { ItemTags } from "./ItemTags";
import { StatusBadge } from "./StatusBadge";

export function CentreView({
  centres,
  shelters,
  allPickups,
  onCreatePickup,
  onCancelPickup,
  onRegisterLocation,
  busyAction,
}) {
  const [selectedCentreId, setSelectedCentreId] = useState("");
  const [selectedShelterId, setSelectedShelterId] = useState("");
  const [items, setItems] = useState({ blankets: 15, winter_coats: 5 });
  const [notes, setNotes] = useState("");

  const [showNewCentre, setShowNewCentre] = useState(false);
  const [newCentre, setNewCentre] = useState({
    name: "",
    area: "",
    address: "",
    contact_phone: "",
  });

  useEffect(() => {
    if (!selectedCentreId && centres.length > 0) {
      setSelectedCentreId(centres[0].location_id);
    }
  }, [centres, selectedCentreId]);

  useEffect(() => {
    if (!selectedShelterId && shelters.length > 0) {
      setSelectedShelterId(shelters[0].location_id);
    }
  }, [shelters, selectedShelterId]);

  const centrePickups = allPickups.filter((p) => p.centre_id === selectedCentreId);

  const handleCreatePickup = async (e) => {
    e.preventDefault();
    if (!selectedCentreId || !selectedShelterId || Object.keys(items).length === 0) {
      return;
    }
    const created = await onCreatePickup({
      centre_id: selectedCentreId,
      shelter_id: selectedShelterId,
      items,
      notes,
    });
    if (created) {
      setNotes("");
    }
  };

  const handleRegisterCentre = async (e) => {
    e.preventDefault();
    const created = await onRegisterLocation({
      location_type: "CENTRE",
      ...newCentre,
    });
    if (created) {
      setSelectedCentreId(created.location_id);
      setNewCentre({ name: "", area: "", address: "", contact_phone: "" });
      setShowNewCentre(false);
    }
  };

  return (
    <div className="two-col-grid">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>Publish Donation Pickup Batch</h2>
            <p className="muted">
              Collection centres dispatch packed winter donations to a shelter in need.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => setShowNewCentre((prev) => !prev)}
          >
            {showNewCentre ? "Hide Form" : "+ Register Centre"}
          </button>
        </div>

        {showNewCentre && (
          <form className="sub-panel form-stack" onSubmit={handleRegisterCentre}>
            <h3>New Collection Centre</h3>
            <input
              required
              placeholder="Centre Name (e.g. South Hall Dropoff)"
              value={newCentre.name}
              onChange={(e) => setNewCentre({ ...newCentre, name: e.target.value })}
            />
            <div className="split-inputs">
              <input
                required
                placeholder="Area / Zone"
                value={newCentre.area}
                onChange={(e) => setNewCentre({ ...newCentre, area: e.target.value })}
              />
              <input
                required
                placeholder="Contact Phone"
                value={newCentre.contact_phone}
                onChange={(e) =>
                  setNewCentre({ ...newCentre, contact_phone: e.target.value })
                }
              />
            </div>
            <input
              required
              placeholder="Street Address"
              value={newCentre.address}
              onChange={(e) => setNewCentre({ ...newCentre, address: e.target.value })}
            />
            <button type="submit" className="btn btn-primary" disabled={busyAction}>
              Save Collection Centre
            </button>
          </form>
        )}

        <form className="form-stack" onSubmit={handleCreatePickup}>
          <label className="field">
            <span>Collection Centre</span>
            <select
              value={selectedCentreId}
              onChange={(e) => setSelectedCentreId(e.target.value)}
              required
            >
              {centres.map((c) => (
                <option key={c.location_id} value={c.location_id}>
                  {c.name} ({c.area})
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            <span>Destination Shelter</span>
            <select
              value={selectedShelterId}
              onChange={(e) => setSelectedShelterId(e.target.value)}
              required
            >
              {shelters.map((s) => (
                <option key={s.location_id} value={s.location_id}>
                  {s.name} ({s.area}) — {s.urgency || "MEDIUM"} urgency
                </option>
              ))}
            </select>
          </label>

          <div className="field">
            <span>Winter Items in Batch</span>
            <ItemsEditor items={items} onChange={setItems} />
          </div>

          <label className="field">
            <span>Pickup Notes (optional)</span>
            <textarea
              rows="2"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Gate code, box count, coordinator contact..."
            />
          </label>

          <button
            type="submit"
            className="btn btn-primary"
            disabled={
              busyAction ||
              !selectedCentreId ||
              !selectedShelterId ||
              Object.keys(items).length === 0
            }
          >
            Publish Pickup for Volunteers
          </button>
        </form>
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Centre Dispatch Tracker</h2>
            <p className="muted">Live status of batches created by this centre</p>
          </div>
          <span className="count-pill">{centrePickups.length} batches</span>
        </div>

        {centrePickups.length === 0 ? (
          <div className="empty-state">No batches posted for the selected centre yet.</div>
        ) : (
          <div className="card-list">
            {centrePickups.map((pickup) => (
              <article key={pickup.pickup_id} className="pickup-card">
                <div className="pickup-top">
                  <div>
                    <div className="route-line">
                      To <strong>{pickup.shelter_name}</strong> ({pickup.shelter_area})
                    </div>
                    <div className="meta-line">
                      {pickup.total_units} items
                      {pickup.volunteer_name
                        ? ` · Volunteer: ${pickup.volunteer_name}`
                        : " · Unassigned"}
                    </div>
                  </div>
                  <StatusBadge value={pickup.status} />
                </div>

                <ItemTags items={pickup.items} />

                {(pickup.status === "AVAILABLE" || pickup.status === "CLAIMED") && (
                  <div className="pickup-actions">
                    <button
                      type="button"
                      className="btn btn-danger btn-sm"
                      disabled={busyAction}
                      onClick={() =>
                        onCancelPickup(pickup.pickup_id, selectedCentreId)
                      }
                    >
                      Cancel Batch
                    </button>
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
