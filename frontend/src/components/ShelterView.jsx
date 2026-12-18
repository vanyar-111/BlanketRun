import { useEffect, useState } from "react";
import { ItemsEditor } from "./ItemsEditor";
import { ItemTags } from "./ItemTags";
import { StatusBadge } from "./StatusBadge";

export function ShelterView({
  shelters,
  allPickups,
  onUpdateNeeds,
  onRegisterLocation,
  busyAction,
}) {
  const [selectedShelterId, setSelectedShelterId] = useState("");
  const [neededItems, setNeededItems] = useState({});
  const [urgency, setUrgency] = useState("HIGH");

  const [showNewShelter, setShowNewShelter] = useState(false);
  const [newShelter, setNewShelter] = useState({
    name: "",
    area: "",
    address: "",
    contact_phone: "",
    urgency: "HIGH",
  });

  useEffect(() => {
    if (!selectedShelterId && shelters.length > 0) {
      setSelectedShelterId(shelters[0].location_id);
    }
  }, [shelters, selectedShelterId]);

  const activeShelter = shelters.find((s) => s.location_id === selectedShelterId);

  useEffect(() => {
    if (activeShelter) {
      setNeededItems(activeShelter.needed_items || {});
      setUrgency(activeShelter.urgency || "MEDIUM");
    }
  }, [activeShelter]);

  const incomingPickups = allPickups.filter(
    (p) => p.shelter_id === selectedShelterId && p.status !== "CANCELLED"
  );

  const handleSaveNeeds = async (e) => {
    e.preventDefault();
    if (!selectedShelterId) return;
    await onUpdateNeeds(selectedShelterId, {
      needed_items: neededItems,
      urgency,
    });
  };

  const handleRegisterShelter = async (e) => {
    e.preventDefault();
    const created = await onRegisterLocation({
      location_type: "SHELTER",
      ...newShelter,
      needed_items: { blankets: 20 },
    });
    if (created) {
      setSelectedShelterId(created.location_id);
      setNewShelter({
        name: "",
        area: "",
        address: "",
        contact_phone: "",
        urgency: "HIGH",
      });
      setShowNewShelter(false);
    }
  };

  return (
    <div className="two-col-grid">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>Shelter Supply Needs</h2>
            <p className="muted">
              Update urgent winter requirements so collection centres can route batches.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => setShowNewShelter((prev) => !prev)}
          >
            {showNewShelter ? "Hide Form" : "+ Register Shelter"}
          </button>
        </div>

        {showNewShelter && (
          <form className="sub-panel form-stack" onSubmit={handleRegisterShelter}>
            <h3>New Winter Shelter</h3>
            <input
              required
              placeholder="Shelter Name"
              value={newShelter.name}
              onChange={(e) => setNewShelter({ ...newShelter, name: e.target.value })}
            />
            <div className="split-inputs">
              <input
                required
                placeholder="Area / Zone"
                value={newShelter.area}
                onChange={(e) => setNewShelter({ ...newShelter, area: e.target.value })}
              />
              <input
                required
                placeholder="Contact Phone"
                value={newShelter.contact_phone}
                onChange={(e) =>
                  setNewShelter({ ...newShelter, contact_phone: e.target.value })
                }
              />
            </div>
            <input
              required
              placeholder="Street Address"
              value={newShelter.address}
              onChange={(e) =>
                setNewShelter({ ...newShelter, address: e.target.value })
              }
            />
            <button type="submit" className="btn btn-primary" disabled={busyAction}>
              Save Shelter
            </button>
          </form>
        )}

        <form className="form-stack" onSubmit={handleSaveNeeds}>
          <label className="field">
            <span>Select Shelter</span>
            <select
              value={selectedShelterId}
              onChange={(e) => setSelectedShelterId(e.target.value)}
            >
              {shelters.map((s) => (
                <option key={s.location_id} value={s.location_id}>
                  {s.name} ({s.area})
                </option>
              ))}
            </select>
          </label>

          {activeShelter && (
            <div className="meta-line">
              {activeShelter.address} · {activeShelter.contact_phone}
            </div>
          )}

          <label className="field">
            <span>Urgency Level</span>
            <select value={urgency} onChange={(e) => setUrgency(e.target.value)}>
              <option value="HIGH">HIGH — Immediate winter shortage</option>
              <option value="MEDIUM">MEDIUM — Restocking needed</option>
              <option value="LOW">LOW — Buffer stock</option>
            </select>
          </label>

          <div className="field">
            <span>Needed Items</span>
            <ItemsEditor
              items={neededItems}
              onChange={setNeededItems}
              addLabel="+ Add need"
            />
          </div>

          <button
            type="submit"
            className="btn btn-primary"
            disabled={busyAction || !selectedShelterId}
          >
            Save Shelter Needs
          </button>
        </form>
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Incoming & Delivered Supplies</h2>
            <p className="muted">Deliveries routed to this shelter</p>
          </div>
          <span className="count-pill">{incomingPickups.length} runs</span>
        </div>

        {incomingPickups.length === 0 ? (
          <div className="empty-state">No active deliveries routed to this shelter yet.</div>
        ) : (
          <div className="card-list">
            {incomingPickups.map((pickup) => (
              <article key={pickup.pickup_id} className="pickup-card">
                <div className="pickup-top">
                  <div>
                    <div className="route-line">
                      From <strong>{pickup.centre_name}</strong> ({pickup.centre_area})
                    </div>
                    <div className="meta-line">
                      {pickup.total_units} units ·{" "}
                      {pickup.volunteer_name
                        ? `Volunteer: ${pickup.volunteer_name}`
                        : "Waiting for volunteer"}
                    </div>
                  </div>
                  <StatusBadge value={pickup.status} />
                </div>

                <ItemTags items={pickup.items} />
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
