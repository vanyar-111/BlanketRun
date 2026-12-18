const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

export class ApiError extends Error {
  constructor(message, { status = 500, code = "API_ERROR" } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function request(path, { method = "GET", body } = {}) {
  const options = {
    method,
    headers: {
      "Content-Type": "application/json",
    },
  };
  if (body !== undefined) {
    options.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, options);
  } catch (networkErr) {
    throw new ApiError(
      `Cannot reach Blanket Run API at ${API_BASE_URL}. Is the backend running?`,
      { status: 0, code: "NETWORK_ERROR" }
    );
  }

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const errInfo = data?.error || {};
    throw new ApiError(
      errInfo.message || `Request failed with status ${response.status}.`,
      {
        status: response.status,
        code: errInfo.code || "HTTP_ERROR",
      }
    );
  }
  return data;
}

export const api = {
  health: () => request("/health"),

  listLocations: async (type) => {
    const query = type ? `?type=${encodeURIComponent(type)}` : "";
    const data = await request(`/locations${query}`);
    return data.locations || [];
  },

  registerLocation: async (payload) => {
    const data = await request("/locations", { method: "POST", body: payload });
    return data.location;
  },

  updateShelterNeeds: async (locationId, payload) => {
    const data = await request(`/locations/${encodeURIComponent(locationId)}/needs`, {
      method: "PATCH",
      body: payload,
    });
    return data.location;
  },

  listPickups: async (params = {}) => {
    const search = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value) search.set(key, value);
    });
    const qs = search.toString();
    const data = await request(`/pickups${qs ? `?${qs}` : ""}`);
    return data.pickups || [];
  },

  createPickup: async (payload) => {
    const data = await request("/pickups", { method: "POST", body: payload });
    return data.pickup;
  },

  claimPickup: async (pickupId, volunteer) => {
    const data = await request(`/pickups/${encodeURIComponent(pickupId)}/claim`, {
      method: "POST",
      body: volunteer,
    });
    return data.pickup;
  },

  updatePickupStatus: async (pickupId, status, actorId) => {
    const data = await request(`/pickups/${encodeURIComponent(pickupId)}/status`, {
      method: "POST",
      body: { status, actor_id: actorId },
    });
    return data.pickup;
  },
};
