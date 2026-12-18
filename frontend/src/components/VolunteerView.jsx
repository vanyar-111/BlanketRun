import { useState } from "react";
import { ItemTags } from "./ItemTags";
import { StatusBadge } from "./StatusBadge";

const PRESET_VOLUNTEERS = [
  { id: "vol_asha", name: "Asha Verma" },
  { id: "vol_bikram", name: "Bikram Patel" },
  { id: "vol_maya", name: "Maya Lin" },
];

export function VolunteerView({
  volunteer,
  onChangeVolunteer,
  availablePickups,
  myPickups,
  busyPickupId,
  onClaim,
  onUpdateStatus,
}) {
  const [customName, setCustomName] = useState("");

  const applyCustomVolunteer = (e) => {
    e.preventDefault();
    const cleaned = customName.trim();
    if (!cleaned) return;
    const slug = cleaned.toLowerCase().replace(/[^a-z0-9]+/g, "_");
    onChangeVolunteer({ id: `vol_${slug}`, name: cleaned });
    setCustomName("");
  };

  return (
    <div className="view-stack">
      <section className="card identity-bar">
        <div>
          <div className="eyebrow">Active Volunteer Profile</div>
          <div className="identity-name">
            {volunteer.name} <span className="mono-id">({volunteer.id})</span>
          </div>
        </div>
        <div className="identity-controls">
          <div className="preset-buttons">
            {PRESET_VOLUNTEERS.map((v) => (
              <button
                key={v.id}
                type="button"
                className={`btn btn-sm ${
                  volunteer.id === v.id ? "btn-primary" : "btn-secondary"
                }`}
                onClick={() => onChangeVolunteer(v)}
              >
                {v.name.split(" ")[0]}
              </button>
            ))}
          </div>
          <form className="inline-form" onSubmit={applyCustomVolunteer}>
            <input
              type="text"
              value={customName}
              onChange={(e) => setCustomName(e.target.value)}
              placeholder="Custom volunteer name..."
              aria-label="Custom volunteer name"
            />
            <button type="submit" className="btn btn-secondary btn-sm">
              Switch
            </button>
          </form>
        </div>
      </section>

      <div className="two-col-grid">
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Open Pickups Ready for Volunteers</h2>
              <p className="muted">
                Protected by DynamoDB conditional writes — only one volunteer can claim a run.
              </p>
            </div>
            <span className="count-pill">{availablePickups.length} open</span>
          </div>

          {availablePickups.length === 0 ? (
            <div className="empty-state">
              No open donation pickups right now. Check back soon or create one in the Collection Centre tab.
            </div>
          ) : (
            <div className="card-list">
              {availablePickups.map((pickup) => (
                <article key={pickup.pickup_id} className="pickup-card">
                  <div className="pickup-top">
                    <div>
                      <div className="route-line">
                        <strong>{pickup.centre_name}</strong> ({pickup.centre_area})
                        <span className="arrow">→</span>
                        <strong>{pickup.shelter_name}</strong> ({pickup.shelter_area})
                      </div>
                      <div className="meta-line">
                        ID: <span className="mono-id">{pickup.pickup_id}</span> ·{" "}
                        {pickup.total_units} total items
                      </div>
                    </div>
                    <StatusBadge value={pickup.status} />
                  </div>

                  <ItemTags items={pickup.items} />
                  {pickup.notes && <p className="notes-box">Note: {pickup.notes}</p>}

                  <div className="pickup-actions">
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={busyPickupId === pickup.pickup_id}
                      onClick={() => onClaim(pickup.pickup_id)}
                    >
                      {busyPickupId === pickup.pickup_id
                        ? "Claiming..."
                        : "Claim Pickup Run"}
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2>My Claimed & Completed Runs</h2>
              <p className="muted">Runs assigned to {volunteer.name}</p>
            </div>
            <span className="count-pill">{myPickups.length} total</span>
          </div>

          {myPickups.length === 0 ? (
            <div className="empty-state">
              You have not claimed any runs yet. Claim an open pickup on the left to start.
            </div>
          ) : (
            <div className="card-list">
              {myPickups.map((pickup) => (
                <article key={pickup.pickup_id} className="pickup-card">
                  <div className="pickup-top">
                    <div>
                      <div className="route-line">
                        <strong>{pickup.centre_name}</strong>
                        <span className="arrow">→</span>
                        <strong>{pickup.shelter_name}</strong>
                      </div>
                      <div className="meta-line">
                        {pickup.total_units} items · v{pickup.version}
                      </div>
                    </div>
                    <StatusBadge value={pickup.status} />
                  </div>

                  <ItemTags items={pickup.items} />

                  <div className="pickup-actions">
                    {pickup.status === "CLAIMED" && (
                      <>
                        <button
                          type="button"
                          className="btn btn-primary"
                          disabled={busyPickupId === pickup.pickup_id}
                          onClick={() =>
                            onUpdateStatus(pickup.pickup_id, "PICKED_UP", volunteer.id)
                          }
                        >
                          Mark Picked Up
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary"
                          disabled={busyPickupId === pickup.pickup_id}
                          onClick={() =>
                            onUpdateStatus(pickup.pickup_id, "AVAILABLE", volunteer.id)
                          }
                        >
                          Release Claim
                        </button>
                      </>
                    )}
                    {pickup.status === "PICKED_UP" && (
                      <button
                        type="button"
                        className="btn btn-success"
                        disabled={busyPickupId === pickup.pickup_id}
                        onClick={() =>
                          onUpdateStatus(pickup.pickup_id, "DELIVERED", volunteer.id)
                        }
                      >
                        Mark Delivered
                      </button>
                    )}
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
