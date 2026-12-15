import { defineConfig } from "@neon/config/v1";

export default defineConfig({
  // Declare your Neon services here
  auth: false,
  // Branch policy: per-branch tuning
  branch: (branch) => {
    if (branch.isDefault) {
      // Default branch: no overrides, uses project defaults
      return {};
    }
    if (!branch.exists && branch.name !== "staging") {
      // Short-lived branches auto-expire; keep the shared staging branch.
      return { ttl: "7d" };
    }
    // Existing branch: no changes
    return {};
  },
});
