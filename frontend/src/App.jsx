import { useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError } from "./api/client";
import { CentreView } from "./components/CentreView";
import { ShelterView } from "./components/ShelterView";
import { VolunteerView } from "./components/VolunteerView";

const TABS = [
  { id: "volunteer", label: "Volunteer Board" },
  { id: "centre", label: "Collection Centre" },
  { id: "shelter", label: "Shelter Portal" },
];

export function App() {
  const [activeTab, setActiveTab] = useState("volunteer");
  const [volunteer, setVolunteer] = useState({
    id: "vol_asha",
    name: "Asha Verma",
  });

  const [locations, setLocations] = useState([]);
  const [availablePickups, setAvailablePickups] = useState([]);
  const [claimedPickups, setClaimedPickups] = useState([]);
  const [pickedUpRuns, setPickedUpRuns] = useState([]);
  const [deliveredRuns, setDeliveredRuns] = useState([]);
  const [myPickups, setMyPickups] = useState([]);

  const [loading, setLoading] = useState(true);
  const [busyPickupId, setBusyPickupId] = useState(null);
  const [busyAction, setBusyAction] = useState(false);
  const [banner, setBanner] = useState(null);

  const refreshData = useCallback(async () => {
    try {
      const [locs, avail, claimed, transit, delivered, mine] = await Promise.all([
        api.listLocations(),
        api.listPickups({ status: "AVAILABLE" }),
        api.listPickups({ status: "CLAIMED" }),
        api.listPickups({ status: "PICKED_UP" }),
        api.listPickups({ status: "DELIVERED" }),
        api.listPickups({ volunteer_id: volunteer.id }),
      ]);
      setLocations(locs);
      setAvailablePickups(avail);
      setClaimedPickups(claimed);
      setPickedUpRuns(transit);
      setDeliveredRuns(delivered);
      setMyPickups(mine);
    } catch (err) {
      setBanner({
        tone: "error",
        text: err instanceof Error ? err.message : "Failed to load Blanket Run data.",
      });
    } finally {
      setLoading(false);
    }
  }, [volunteer.id]);

  useEffect(() => {
    refreshData();
  }, [refreshData]);

  const centres = useMemo(
    () => locations.filter((l) => l.location_type === "CENTRE"),
    [locations]
  );
  const shelters = useMemo(
    () => locations.filter((l) => l.location_type === "SHELTER"),
    [locations]
  );
  const allPickups = useMemo(
    () => [...availablePickups, ...claimedPickups, ...pickedUpRuns, ...deliveredRuns],
    [availablePickups, claimedPickups, pickedUpRuns, deliveredRuns]
  );
  const highUrgencyShelters = useMemo(
    () => shelters.filter((s) => s.urgency === "HIGH").length,
    [shelters]
  );

  const handleClaim = async (pickupId) => {
    setBusyPickupId(pickupId);
    setBanner(null);
    try {
      const claimed = await api.claimPickup(pickupId, {
        volunteer_id: volunteer.id,
        volunteer_name: volunteer.name,
      });
      setBanner({
        tone: "success",
        text: `Claimed run ${claimed.pickup_id} (${claimed.centre_name} → ${claimed.shelter_name}).`,
      });
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setBanner({
          tone: "warning",
          text: `Race conflict prevented (409): ${err.message} Feed refreshed.`,
        });
      } else {
        setBanner({
          tone: "error",
          text: err instanceof Error ? err.message : "Could not claim pickup.",
        });
      }
    } finally {
      setBusyPickupId(null);
      await refreshData();
    }
  };

  const handleUpdateStatus = async (pickupId, status, actorId) => {
    setBusyPickupId(pickupId);
    setBusyAction(true);
    setBanner(null);
    try {
      await api.updatePickupStatus(pickupId, status, actorId);
      setBanner({
        tone: "success",
        text: `Pickup ${pickupId} updated to ${status.replaceAll("_", " ")}.`,
      });
    } catch (err) {
      setBanner({
        tone: "error",
        text: err instanceof Error ? err.message : "Could not update pickup status.",
      });
    } finally {
      setBusyPickupId(null);
      setBusyAction(false);
      await refreshData();
    }
  };

  const handleCreatePickup = async (payload) => {
    setBusyAction(true);
    setBanner(null);
    try {
      const created = await api.createPickup(payload);
      setBanner({
        tone: "success",
        text: `Published pickup ${created.pickup_id} (${created.total_units} items) for volunteers.`,
      });
      await refreshData();
      return created;
    } catch (err) {
      setBanner({
        tone: "error",
        text: err instanceof Error ? err.message : "Failed to publish pickup.",
      });
      return null;
    } finally {
      setBusyAction(false);
    }
  };

  const handleRegisterLocation = async (payload) => {
    setBusyAction(true);
    setBanner(null);
    try {
      const created = await api.registerLocation(payload);
      setBanner({
        tone: "success",
        text: `Registered ${created.location_type.toLowerCase()} "${created.name}".`,
      });
      await refreshData();
      return created;
    } catch (err) {
      setBanner({
        tone: "error",
        text: err instanceof Error ? err.message : "Failed to register location.",
      });
      return null;
    } finally {
      setBusyAction(false);
    }
  };

  const handleUpdateNeeds = async (locationId, payload) => {
    setBusyAction(true);
    setBanner(null);
    try {
      const updated = await api.updateShelterNeeds(locationId, payload);
      setBanner({
        tone: "success",
        text: `Updated winter needs for "${updated.name}" (${updated.urgency} urgency).`,
      });
      await refreshData();
    } catch (err) {
      setBanner({
        tone: "error",
        text: err instanceof Error ? err.message : "Failed to update shelter needs.",
      });
    } finally {
      setBusyAction(false);
    }
  };

  return (
    <div className="app-shell">
      <header className="hero-header">
        <div className="container header-inner">
          <div>
            <div className="brand-badge">Winter Aid Logistics</div>
            <h1>Blanket Run</h1>
            <p className="subtitle">
              Coordinating collection centres, volunteer drivers, and winter shelters in real time.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={refreshData}
            disabled={loading}
          >
            {loading ? "Syncing..." : "Refresh Feed"}
          </button>
        </div>

        <div className="container stats-grid">
          <div className="stat-card">
            <span className="stat-label">Open Pickups</span>
            <strong className="stat-value">{availablePickups.length}</strong>
          </div>
          <div className="stat-card">
            <span className="stat-label">Claimed / In Transit</span>
            <strong className="stat-value">
              {claimedPickups.length + pickedUpRuns.length}
            </strong>
          </div>
          <div className="stat-card">
            <span className="stat-label">Delivered Runs</span>
            <strong className="stat-value">{deliveredRuns.length}</strong>
          </div>
          <div className="stat-card">
            <span className="stat-label">High-Urgency Shelters</span>
            <strong className="stat-value urgent-num">{highUrgencyShelters}</strong>
          </div>
        </div>
      </header>

      <main className="container main-content">
        <nav className="tab-bar" aria-label="Role Views">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              className={`tab-btn ${activeTab === tab.id ? "active" : ""}`}
              onClick={() => setActiveTab(tab.id)}
            >
              {tab.label}
            </button>
          ))}
        </nav>

        {banner && (
          <div className={`banner banner-${banner.tone}`} role="status">
            <span>{banner.text}</span>
            <button
              type="button"
              className="banner-close"
              onClick={() => setBanner(null)}
              aria-label="Dismiss notification"
            >
              ×
            </button>
          </div>
        )}

        {loading ? (
          <div className="card empty-state">Loading Blanket Run coordination data...</div>
        ) : (
          <>
            {activeTab === "volunteer" && (
              <VolunteerView
                volunteer={volunteer}
                onChangeVolunteer={setVolunteer}
                availablePickups={availablePickups}
                myPickups={myPickups}
                busyPickupId={busyPickupId}
                onClaim={handleClaim}
                onUpdateStatus={handleUpdateStatus}
              />
            )}

            {activeTab === "centre" && (
              <CentreView
                centres={centres}
                shelters={shelters}
                allPickups={allPickups}
                onCreatePickup={handleCreatePickup}
                onCancelPickup={(id, centreId) =>
                  handleUpdateStatus(id, "CANCELLED", centreId)
                }
                onRegisterLocation={handleRegisterLocation}
                busyAction={busyAction}
              />
            )}

            {activeTab === "shelter" && (
              <ShelterView
                shelters={shelters}
                allPickups={allPickups}
                onUpdateNeeds={handleUpdateNeeds}
                onRegisterLocation={handleRegisterLocation}
                busyAction={busyAction}
              />
            )}
          </>
        )}
      </main>
    </div>
  );
}

export default App;
