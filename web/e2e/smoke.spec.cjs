const { test, expect } = require("@playwright/test");

test.beforeEach(async ({ page }) => {
  await page.route("**/api/v1/**", async route => {
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ detail: "CI fixture: API data is intentionally unavailable" }),
    });
  });
});

test("all public workspaces render and protected workspaces show the sign-in gate", async ({ page }) => {
  const pageErrors = [];
  page.on("pageerror", error => pageErrors.push(error.message));

  const publicRoutes = [
    ["/", "City overview"],
    ["/integrated-indicators", "Integrated indicators"],
    ["/heat-exposure", "Heat & exposure"],
    ["/population", "Population analysis"],
    ["/wards", "Planning-area profiles"],
    ["/evidence", "Evidence library"],
    ["/data", "Data sources"],
    ["/methodology", "Methodology"],
  ];

  for (const [path, heading] of publicRoutes) {
    await page.goto(path);
    await expect(page.getByRole("navigation", { name: "Main navigation" })).toBeVisible();
    await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
  }

  const protectedRoutes = [
    "/adaptation",
    "/scenarios",
    "/equity",
    "/decisions",
    "/monitoring",
  ];

  for (const path of protectedRoutes) {
    await page.goto(path);
    await expect(
      page.getByRole("heading", { name: "Sign in to access planning and evidence tools" }),
    ).toBeVisible();
  }

  await page.goto("/data");
  await expect(page.getByText("Sign in required for verified data intake")).toBeVisible();
  await expect(page.getByText(/Anonymous uploads are disabled/)).toBeVisible();

  const adminRoutes = [
    "/admin/reviewers",
    "/admin/invitations",
    "/admin/governance",
    "/admin/audit",
    "/admin/datasets",
  ];
  for (const path of adminRoutes) {
    await page.goto(path);
    await expect(page).toHaveURL("http://127.0.0.1:4173/");
  }
  expect(pageErrors).toEqual([]);
});

test("dashboard identifies held screening publication and disables snapshot export", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Screening report not published" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Export screening snapshot" })).toBeDisabled();
  await expect(page.getByText(/citywide heat indicators remain withheld/i)).toBeVisible();
});

test("scenario analysis distinguishes user assumptions from measured outcomes", async ({ page }) => {
  const now = Math.floor(Date.now() / 1000);
  const userId = "22222222-2222-4222-8222-222222222222";
  const user = {
    id: userId,
    aud: "authenticated",
    role: "authenticated",
    email: "planner@example.test",
    app_metadata: { provider: "email", providers: ["email"], heatadapt_roles: [] },
    user_metadata: {},
    created_at: new Date(now * 1000).toISOString(),
    updated_at: new Date(now * 1000).toISOString(),
  };
  const encode = value => Buffer.from(JSON.stringify(value)).toString("base64url");
  const accessToken = `${encode({ alg: "HS256", typ: "JWT" })}.${encode({
    sub: userId, aud: "authenticated", role: "authenticated",
    exp: now + 3600, iat: now, aal: "aal1",
  })}.mock-signature`;
  await page.addInitScript(session => {
    window.sessionStorage.setItem("uhi-supabase-auth", JSON.stringify(session));
  }, {
    access_token: accessToken,
    token_type: "bearer",
    expires_in: 3600,
    expires_at: now + 3600,
    refresh_token: "mock-refresh-token",
    user,
  });
  await page.route("**/auth/v1/user*", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify(user),
  }));

  await page.goto("/scenarios");
  await expect(page.getByText(/not measured Blantyre outcomes or validated area scores/)).toBeVisible();
});

test("dashboard validates all Sentinel-3 planning-area summaries before reporting coverage", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "City overview", exact: true })).toBeVisible();
  const sentinelMetric = page.locator(".metric-card").filter({ hasText: "Areas with Sentinel-3 LST" });
  await expect(sentinelMetric.getByText("26", { exact: true })).toBeVisible();
  await expect(sentinelMetric).toContainText("1 km morning snapshots · review required");
});

test("dashboard withholds the Sentinel-3 area count when a summary record is malformed", async ({ page }) => {
  await page.route("**/data/sentinel3_slstr_lst_2025_planning_areas.json", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      record_type: "sentinel3_slstr_lst_planning_area_screening",
      status: "review_required",
      observation_count: 1,
      observations: [{}],
      planning_area_summary: Array.from({ length: 26 }, (_, index) => ({
        ID_: `area-${index + 1}`,
        area_name: `Area ${index + 1}`,
        mean_of_scene_means_c: 34,
        median_of_scene_means_c: 34,
        status: "review_required",
        valid_pixel_observations: 10,
        valid_scene_count: 1,
      })).map((area, index) => index === 4 ? { ...area, valid_scene_count: -1 } : area),
    }),
  }));
  await page.goto("/");
  const sentinelMetric = page.locator(".metric-card").filter({ hasText: "Areas with Sentinel-3 LST" });
  await expect(sentinelMetric.getByText("—", { exact: true })).toBeVisible();
  await expect(sentinelMetric).toContainText("Source summary unavailable");
});

test("integrated planning-area polygons remain individually accessible and selectable", async ({ page }) => {
  const ids = Array.from({ length: 26 }, (_, index) => `area-${index + 1}`);
  const features = ids.map((id, index) => {
    const column = index % 5;
    const row = Math.floor(index / 5);
    const west = 35 + column * 0.03;
    const south = -15.8 + row * 0.03;
    const ring = [
      [west, south], [west + 0.02, south],
      [west + 0.02, south + 0.02], [west, south + 0.02],
      [west, south],
    ];
    return {
      type: "Feature",
      properties: { ID_: id, area_name: `Area ${index + 1}` },
      geometry: { type: "Polygon", coordinates: [ring] },
    };
  });
  const indicatorIds = [
    "worldpop_population_estimate", "worldpop_population_density",
    "ndvi_sep_mean", "ndvi_oct_mean", "worldcover_tree_cover_fraction",
    "worldcover_shrubland_fraction", "worldcover_grassland_fraction",
    "worldcover_cropland_fraction", "worldcover_built_up_fraction",
    "worldcover_bare_sparse_fraction", "worldcover_water_fraction",
    "osm_building_footprint_fraction", "osm_road_length_density",
    "osm_building_density", "osm_amenity_density",
  ];
  await page.route("**/api/v1/boundary", route => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({
      status: "available",
      bounds_wgs84: [35, -15.8, 35.2, -15.6],
      feature_count: 26,
      authority_note: "Synthetic browser fixture only.",
      validation_note: "Synthetic browser fixture only.",
      geojson: { type: "FeatureCollection", features },
    }),
  }));
  await page.route("**/api/v1/integrated-dataset", route => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({
      record_type: "blantyre_planning_area_integrated_dataset",
      area_count: 26,
      overall_status: "review_required",
      limitations: ["Synthetic browser fixture only."],
      records: ids.map((ID_, index) => ({
        ID_, worldpop_population_estimate_people: 1000 + index,
        worldpop_valid_fraction: 0.9,
      })),
    }),
  }));
  await page.route("**/api/v1/indicator-catalogue", route => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({
      indicator_count: 15,
      overall_review_status: "review_required",
      indicators: indicatorIds.map((indicator_id, index) => ({
        indicator_id,
        name: index === 0 ? "Population estimate" : `Indicator ${index + 1}`,
        domain: "Synthetic fixture",
        unit: index === 0 ? "people" : "unit",
        reference_period: "Synthetic fixture",
        source_id: "fixture-only",
        spatial_method: "Synthetic fixture only.",
        limitations: ["Not real analytical data."],
        review_status: "review_required",
      })),
    }),
  }));
  await page.route("**/api/v1/indicator-readiness", route => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({
      status: "review_required",
      indicator_count: 15,
      comparison_readiness: { approved_comparisons: 0, pairwise_results: [] },
    }),
  }));

  await page.goto("/integrated-indicators");
  const map = page.locator(".integrated-map");
  await expect(map).toHaveAttribute("role", "group");
  const firstArea = map.locator('[role="button"]').first();
  await expect(firstArea).toHaveAttribute("aria-label", /Planning area Area 1, area-1\. Population estimate: 1,000/);
  await firstArea.focus();
  await page.keyboard.press("Enter");
  await expect(firstArea).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".integrated-detail")).toContainText("area-1");
  await expect(page.locator(".integrated-detail")).toContainText("1,000");
});

test("feasibility results are cleared when the assessment manifest changes", async ({ page }) => {
  const now = Math.floor(Date.now() / 1000);
  const userId = "22222222-2222-4222-8222-222222222222";
  const user = {
    id: userId, aud: "authenticated", role: "authenticated",
    email: "planner@example.test",
    app_metadata: { provider: "email", providers: ["email"], heatadapt_roles: [] },
    user_metadata: {},
    created_at: new Date(now * 1000).toISOString(),
    updated_at: new Date(now * 1000).toISOString(),
  };
  const encode = value => Buffer.from(JSON.stringify(value)).toString("base64url");
  const accessToken = `${encode({ alg: "HS256", typ: "JWT" })}.${encode({
    sub: userId, aud: "authenticated", role: "authenticated",
    exp: now + 3600, iat: now, aal: "aal1",
  })}.mock-signature`;
  await page.addInitScript(session => {
    window.sessionStorage.setItem("uhi-supabase-auth", JSON.stringify(session));
  }, {
    access_token: accessToken, token_type: "bearer", expires_in: 3600,
    expires_at: now + 3600, refresh_token: "mock-refresh-token", user,
  });
  await page.route("**/auth/v1/user*", route => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(user),
  }));
  await page.route("**/api/v1/interventions/feasibility-assess", route => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({
      status: "review_required", assessment_id: "FA-001",
      known_cost_subtotal: 0, cost_unit: "MWK", lifecycle_years: 10,
      cost_total_status: "incomplete", missing_criteria: [],
      failed_criteria: [], missing_cost_categories: [], criteria: [],
      limitations: ["Synthetic browser fixture only."],
    }),
  }));

  await page.goto("/adaptation");
  const manifest = page.getByLabel("Assessment manifest (JSON)");
  await expect(manifest).toBeVisible();
  await page.getByRole("button", { name: "Assess feasibility" }).click();
  const result = page.getByRole("region", { name: "Feasibility assessment result" });
  await expect(result).toBeVisible();
  await expect(result).toContainText("FA-001");
  await manifest.fill(JSON.stringify({ assessment_id: "FA-002" }));
  await expect(result).toHaveCount(0);
});

test("equity results are cleared when calculation inputs change", async ({ page }) => {
  const now = Math.floor(Date.now() / 1000);
  const userId = "22222222-2222-4222-8222-222222222222";
  const user = {
    id: userId,
    aud: "authenticated",
    role: "authenticated",
    email: "planner@example.test",
    app_metadata: { provider: "email", providers: ["email"], heatadapt_roles: [] },
    user_metadata: {},
    created_at: new Date(now * 1000).toISOString(),
    updated_at: new Date(now * 1000).toISOString(),
  };
  const encode = value => Buffer.from(JSON.stringify(value)).toString("base64url");
  const accessToken = `${encode({ alg: "HS256", typ: "JWT" })}.${encode({
    sub: userId, aud: "authenticated", role: "authenticated",
    exp: now + 3600, iat: now, aal: "aal1",
  })}.mock-signature`;
  await page.addInitScript(session => {
    window.sessionStorage.setItem("uhi-supabase-auth", JSON.stringify(session));
  }, {
    access_token: accessToken, token_type: "bearer", expires_in: 3600,
    expires_at: now + 3600, refresh_token: "mock-refresh-token", user,
  });
  await page.route("**/auth/v1/user*", route => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(user),
  }));
  await page.route("**/api/v1/decisions", route => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify([]),
  }));
  await page.route("**/api/v1/equity/metrics/calculate", route => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({
      metric_id: "EQ-01", status: "blocked_missing_data", value: null,
      unit: "proportion", formula: "numerator / denominator",
      explanation: "Synthetic browser fixture result.",
      source_ids: ["fixture"], source_versions: ["v1"],
      geography: "Blantyre", boundary_version: "boundary-v1",
      reference_period: "2025", limitations: ["Synthetic fixture only."],
    }),
  }));

  await page.goto("/equity");
  await expect(page.getByRole("heading", { name: "Equity metric calculator" })).toBeVisible();
  await page.getByLabel("Eligible population reached").fill("10");
  await page.getByLabel("Total eligible population").fill("100");
  await page.getByLabel("Source dataset IDs").fill("fixture");
  await page.getByLabel("Matching source versions").fill("v1");
  await page.getByLabel("Boundary version").fill("boundary-v1");
  await page.getByLabel("Reference period").fill("2025");
  await page.getByRole("button", { name: "Calculate provisional metric" }).click();
  const result = page.getByRole("region", { name: "Equity metric calculation result" });
  await expect(result).toBeVisible();
  await expect(result).toContainText("Synthetic browser fixture result.");
  await page.getByLabel("Eligible population reached").fill("20");
  await expect(result).toHaveCount(0);
});

test("dashboard export and mobile navigation controls use non-submit button types", async ({ page }) => {
  await page.route("**/api/v1/data-readiness", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      total_sources: 0, verified_sources: 0, downloaded_sources: 0,
      assessed_sources: 0, planned_sources: 0, items: [],
    }),
  }));
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Export screening snapshot" })).toHaveAttribute("type", "button");
  await expect(page.getByRole("button", { name: "Export readiness JSON" })).toHaveAttribute("type", "button");

  await page.setViewportSize({ width: 375, height: 812 });
  await page.getByRole("button", { name: "Open navigation" }).click();
  await expect(page.getByRole("button", { name: "Close menu" })).toHaveAttribute("type", "button");
  await expect(page.getByRole("button", { name: "Close navigation" })).toHaveAttribute("type", "button");
});

test("mobile navigation closes with Escape and restores focus", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  const openButton = page.getByRole("button", { name: "Open navigation" });
  const navigation = page.getByRole("navigation", { name: "Main navigation" });
  await expect(openButton).toHaveAttribute("aria-expanded", "false");
  await expect(navigation).toBeHidden();
  await openButton.click();
  await expect(openButton).toHaveAttribute("aria-expanded", "true");
  await expect(navigation).toBeVisible();
  await expect(page.getByRole("button", { name: "Close menu" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(openButton).toHaveAttribute("aria-expanded", "false");
  await expect(openButton).toBeFocused();
});

test("route changes move keyboard focus to the main workspace", async ({ page }) => {
  await page.goto("/");
  const destination = page.getByRole("link", { name: "Heat & exposure" });
  await destination.click();
  await expect(page).toHaveURL(/\/heat-exposure$/);
  await expect(page.locator("#main-content")).toBeFocused();
});

test("project breadcrumb identifies the study and unknown routes show a clear page state", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator(".breadcrumb")).toContainText("Blantyre heat study");
  await page.goto("/unknown-route");
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await expect(page.getByText("This page is not available.")).toBeVisible();
});

test("sign-in popover opens and password recovery route is reachable", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByText("Project account sign-in")).toBeVisible();
  await page.getByRole("link", { name: "Forgot password?" }).click();
  await expect(page).toHaveURL(/\/account\/recovery$/);
  await expect(page.locator(".app-shell")).toBeVisible();
});

test("the optional OSM geometry overlay is not requested on initial heat-page load", async ({ page }) => {
  const geometryRequests = [];
  page.on("request", request => {
    if (request.url().includes("/api/v1/osm-context-geometry")) {
      geometryRequests.push(request.url());
    }
  });

  await page.goto("/heat-exposure");
  await expect(page.getByRole("heading", { name: "Heat & exposure", exact: true })).toBeVisible();
  await page.waitForTimeout(1_500);
  expect(geometryRequests).toEqual([]);
});


test("platform administrators receive a TOTP enrollment prompt when no verified factor exists", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  const now = Math.floor(Date.now() / 1000);
  const userId = "11111111-1111-4111-8111-111111111111";
  const user = {
    id: userId,
    aud: "authenticated",
    role: "authenticated",
    email: "admin@example.test",
    app_metadata: { provider: "email", providers: ["email"], heatadapt_roles: ["platform_admin"] },
    user_metadata: {},
    created_at: new Date(now * 1000).toISOString(),
    updated_at: new Date(now * 1000).toISOString(),
  };
  const encode = value => Buffer.from(JSON.stringify(value)).toString("base64url");
  const accessToken = `${encode({ alg: "HS256", typ: "JWT" })}.${encode({
    sub: userId,
    aud: "authenticated",
    role: "authenticated",
    exp: now + 3600,
    iat: now,
    aal: "aal1",
  })}.mock-signature`;
  const session = {
    access_token: accessToken,
    token_type: "bearer",
    expires_in: 3600,
    expires_at: now + 3600,
    refresh_token: "mock-refresh-token",
    user,
  };

  await page.addInitScript(storedSession => {
    window.sessionStorage.setItem("uhi-supabase-auth", JSON.stringify(storedSession));
  }, session);

  await page.route("**/auth/v1/user*", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify(user),
  }));

  await page.route("**/api/v1/admin/mfa/status", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      ready: false,
      aal: "aal1",
      has_verified_factor: false,
      verified_factor_types: [],
      factor_count: 0,
      next_step: "Enroll and verify an MFA factor, then refresh the Supabase session.",
    }),
  }));

  await page.route("**/auth/v1/factors**", async route => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    if (request.method() === "GET" && pathname.endsWith("/factors")) {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ all: [], totp: [], phone: [] }),
      });
      return;
    }
    if (request.method() === "POST" && pathname.endsWith("/factors")) {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "mock-totp-factor",
          type: "totp",
          status: "unverified",
          friendly_name: "Urban Heat Intelligence administrator",
          totp: {
            qr_code: "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12'%3E%3C/svg%3E",
            secret: "JBSWY3DPEHPK3PXP",
            uri: "otpauth://totp/UHI:admin@example.test?secret=JBSWY3DPEHPK3PXP",
          },
        }),
      });
      return;
    }
    if (request.method() === "POST" && pathname.endsWith("/mock-totp-factor/challenge")) {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ id: "mock-totp-challenge", type: "totp" }),
      });
      return;
    }
    await route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ message: "Unexpected MFA request" }) });
  });

  await page.goto("/");
  await expect(page.getByRole("button", { name: "Set up MFA" })).toBeVisible();
  await page.getByRole("button", { name: "Set up MFA" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page.getByAltText("Authenticator setup QR code")).toBeVisible();
  await expect(page.locator(".admin-mfa-secret")).toHaveText("JBSWY3DPEHPK3PXP");
  await expect(page.getByLabel("Authenticator code")).toBeVisible();
  const hasHorizontalOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(hasHorizontalOverflow).toBe(false);
});

test("OSM road overlay loads only after the user selects it", async ({ page }) => {
  let geometryRequests = 0;
  await page.route("**/api/v1/osm-context-geometry", async route => {
    geometryRequests += 1;
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ detail: "No acquired OSM geometry extract is published" }),
    });
  });

  await page.goto("/heat-exposure");
  const selector = page.getByRole("combobox", {
    name: "Select OpenStreetMap feature geometry overlay",
  });
  await expect(selector).toBeEnabled();
  expect(geometryRequests).toBe(0);
  await selector.selectOption("road");
  await expect.poll(() => geometryRequests).toBe(1);
  await expect(page.getByText("No acquired OSM geometry extract is published.")).toBeVisible();
});

test("public and protected workspaces fit desktop, tablet and mobile viewports", async ({ page }) => {
  const publicRoutes = [
    ["/", "City overview"],
    ["/integrated-indicators", "Integrated indicators"],
    ["/heat-exposure", "Heat & exposure"],
    ["/population", "Population analysis"],
    ["/wards", "Planning-area profiles"],
    ["/evidence", "Evidence library"],
    ["/data", "Data sources"],
    ["/methodology", "Methodology"],
  ];
  const protectedRoutes = [
    "/adaptation",
    "/scenarios",
    "/equity",
    "/decisions",
    "/monitoring",
  ];
  const viewports = [
    { name: "mobile", width: 375, height: 812 },
    { name: "tablet", width: 768, height: 1024 },
    { name: "desktop", width: 1440, height: 900 },
  ];

  for (const viewport of viewports) {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    for (const [path, heading] of publicRoutes) {
      await page.goto(path);
      await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
      const overflow = await page.evaluate(() => ({
        viewport: window.innerWidth,
        document: document.documentElement.scrollWidth,
        body: document.body.scrollWidth,
      }));
      expect(
        overflow.document <= overflow.viewport && overflow.body <= overflow.viewport,
        `${viewport.name} horizontal overflow on ${path}: ${JSON.stringify(overflow)}`,
      ).toBe(true);
    }
    for (const path of protectedRoutes) {
      await page.goto(path);
      await expect(
        page.getByRole("heading", { name: "Sign in to access planning and evidence tools" }),
      ).toBeVisible();
      const overflow = await page.evaluate(() => ({
        viewport: window.innerWidth,
        document: document.documentElement.scrollWidth,
        body: document.body.scrollWidth,
      }));
      expect(
        overflow.document <= overflow.viewport && overflow.body <= overflow.viewport,
        `${viewport.name} horizontal overflow on protected route ${path}: ${JSON.stringify(overflow)}`,
      ).toBe(true);
    }
  }
});


test("data-intake upload forms are hidden when durable storage is unavailable", async ({ page }) => {
  const now = Math.floor(Date.now() / 1000);
  const userId = "22222222-2222-4222-8222-222222222222";
  const user = {
    id: userId,
    aud: "authenticated",
    role: "authenticated",
    email: "reviewer@example.test",
    app_metadata: { provider: "email", providers: ["email"], heatadapt_roles: ["artifact_reviewer"] },
    user_metadata: {},
    created_at: new Date(now * 1000).toISOString(),
    updated_at: new Date(now * 1000).toISOString(),
  };
  const encode = value => Buffer.from(JSON.stringify(value)).toString("base64url");
  const accessToken = `${encode({ alg: "HS256", typ: "JWT" })}.${encode({
    sub: userId,
    aud: "authenticated",
    role: "authenticated",
    exp: now + 3600,
    iat: now,
    aal: "aal1",
  })}.mock-signature`;
  const session = {
    access_token: accessToken,
    token_type: "bearer",
    expires_in: 3600,
    expires_at: now + 3600,
    refresh_token: "mock-refresh-token",
    user,
  };

  await page.addInitScript(storedSession => {
    window.sessionStorage.setItem("uhi-supabase-auth", JSON.stringify(storedSession));
  }, session);

  await page.route("**/auth/v1/user*", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify(user),
  }));
  const unavailable = {
    detail: "Data-intake uploads and review manifests are disabled on this deployment until durable object storage is configured. No file was saved.",
    code: "durable_artifact_storage_unavailable",
  };
  await page.route("**/api/v1/data-intake/artifacts", route => route.fulfill({
    status: 503,
    contentType: "application/json",
    body: JSON.stringify(unavailable),
  }));
  await page.route("**/api/v1/data-intake/geojson", route => route.fulfill({
    status: 503,
    contentType: "application/json",
    body: JSON.stringify(unavailable),
  }));

  await page.goto("/data");
  await expect(page.getByText(/Data-intake uploads and review manifests are disabled/).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Inspect and upload file" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Inspect and upload GeoJSON" })).toHaveCount(0);
});

test("dashboard and integrated indicators show Sentinel-3 as coarse review-required context", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Areas with Sentinel-3 LST")).toBeVisible();
  await expect(page.getByText("11 scenes · Sep–Oct 2025")).toBeVisible();
  await expect(page.getByText("Screening publication held")).toBeVisible();

  const ids = Array.from({ length: 26 }, (_, index) => `AREA-${String(index + 1).padStart(2, "0")}`);
  const features = ids.map((id) => ({
    type: "Feature",
    properties: { ID_: id, area_name: id },
    geometry: {
      type: "Polygon",
      coordinates: [[[34.8, -15.8], [34.82, -15.8], [34.82, -15.82], [34.8, -15.82], [34.8, -15.8]]],
    },
  }));
  const records = ids.map((id, index) => ({
    ID_: id,
    worldpop_population_estimate_people: 1000 + index,
    ndvi_sep_mean: 0.3 + index / 1000,
    ndvi_oct_mean: 0.35 + index / 1000,
    worldcover_class_10_fraction: 0.1,
    worldcover_class_50_fraction: 0.2,
    osm_mapped_building_footprint_fraction: 0.05,
    osm_mapped_road_length_km_per_km2: 2.1,
  }));
  const indicators = Array.from({ length: 15 }, (_, index) => ({
    indicator_id: index === 0 ? "worldpop_population_estimate" : `test_indicator_${index}`,
    name: index === 0 ? "Population estimate" : `Test indicator ${index}`,
    domain: "population",
    unit: "people",
    reference_period: "2024",
    source_id: "worldpop-population",
    spatial_method: "Planning-area zonal summary",
    limitations: ["Synthetic browser-test fixture only."],
    review_status: "review_required",
  }));

  await page.route("**/api/v1/boundary", (route) => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      status: "available",
      bounds_wgs84: [34.7, -15.9, 35.0, -15.6],
      feature_count: 26,
      geojson: { type: "FeatureCollection", features },
      authority_note: "Test fixture only.",
      validation_note: "Synthetic browser-test geometry.",
    }),
  }));
  await page.route("**/api/v1/integrated-dataset", (route) => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      record_type: "blantyre_planning_area_integrated_dataset",
      area_count: 26,
      overall_status: "review_required",
      records,
      limitations: ["Synthetic browser-test fixture only."],
    }),
  }));
  await page.route("**/api/v1/indicator-catalogue", (route) => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      indicator_count: 15,
      overall_review_status: "review_required",
      indicators,
    }),
  }));
  await page.route("**/api/v1/indicator-readiness", (route) => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      status: "review_required",
      indicator_count: 15,
      comparison_readiness: { approved_comparisons: 0, pairwise_results: [] },
    }),
  }));

  await page.goto("/integrated-indicators");
  const panel = page.locator("section.integrated-catalogue-detail").filter({
    has: page.getByRole("heading", {
      name: "Sentinel-3 morning land-surface temperature",
      exact: true,
    }),
  });
  await expect(panel).toBeVisible();
  await expect(panel.getByText("1 km", { exact: true })).toBeVisible();
  await expect(panel.getByText("11", { exact: true })).toBeVisible();
  await expect(panel.getByText("1,402", { exact: true })).toBeVisible();
  await expect(panel.getByText("26 / 26", { exact: true })).toBeVisible();
  await expect(panel.getByText("Review required", { exact: true })).toBeVisible();
});


test("workspace navigation updates the document title and moves focus to main content", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveTitle(/Overview \| Urban Heat Intelligence/);
  await page.getByRole("link", { name: "Methodology" }).click();
  await expect(page).toHaveTitle(/Methodology \| Urban Heat Intelligence/);
  await expect(page.getByRole("heading", { name: "Spatial indicator definitions" })).toBeVisible();
  await expect.poll(() => page.evaluate(() => document.activeElement?.id)).toBe("main-content");
});

test("skip navigation link moves keyboard users to the main workspace", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("Tab");
  const skipLink = page.getByRole("link", { name: "Skip to main content" });
  await expect(skipLink).toBeFocused();
  await page.keyboard.press("Enter");
  await expect.poll(() => page.evaluate(() => document.activeElement?.id)).toBe("main-content");
});


test("satellite indicator workspaces distinguish loading from unavailable data", async ({ page }) => {
  await page.route("**/api/v1/vegetation-indicators", async route => {
    await page.waitForTimeout(250);
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ detail: "No Sentinel-2 planning-area summary is published." }),
    });
  });
  await page.route("**/api/v1/worldcover-indicators", async route => {
    await page.waitForTimeout(250);
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ detail: "No reviewed WorldCover planning-area summary is published." }),
    });
  });

  await page.goto("/heat-exposure");
  await expect(page.getByRole("heading", { name: "Loading vegetation indicators" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Loading land-cover indicators" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry vegetation report" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Retry WorldCover report" })).toBeDisabled();

  await expect(page.getByRole("heading", { name: "Vegetation indicators unavailable" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Land-cover indicators unavailable" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry vegetation report" })).toBeEnabled();
  await expect(page.getByRole("button", { name: "Retry WorldCover report" })).toBeEnabled();
});

test("administrator audit log rejects malformed event records before rendering", async ({ page }) => {
  const now = Math.floor(Date.now() / 1000);
  const userId = "33333333-3333-4333-8333-333333333333";
  const user = {
    id: userId, aud: "authenticated", role: "authenticated",
    email: "admin@example.test",
    app_metadata: { provider: "email", providers: ["email"], heatadapt_roles: ["platform_admin"] },
    user_metadata: {},
    created_at: new Date(now * 1000).toISOString(),
    updated_at: new Date(now * 1000).toISOString(),
  };
  const encode = value => Buffer.from(JSON.stringify(value)).toString("base64url");
  const accessToken = `${encode({ alg: "HS256", typ: "JWT" })}.${encode({
    sub: userId, aud: "authenticated", role: "authenticated",
    exp: now + 3600, iat: now, aal: "aal1",
  })}.mock-signature`;
  await page.addInitScript(session => {
    window.sessionStorage.setItem("uhi-supabase-auth", JSON.stringify(session));
  }, {
    access_token: accessToken, token_type: "bearer", expires_in: 3600,
    expires_at: now + 3600, refresh_token: "mock-refresh-token", user,
  });
  await page.route("**/auth/v1/user*", route => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(user),
  }));
  await page.route("**/api/v1/admin/audit-events**", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      verified: true,
      events: [{
        event_id: 1, chain_position: 1, event_uuid: "not-a-uuid",
        occurred_at: new Date(now * 1000).toISOString(),
        actor_subject: "admin-subject", actor_email: null,
        action: "test_action", target_subject: null, target_email: null,
        outcome: "succeeded", reason: null, request_id: null,
        details: {}, previous_event_hash: null,
        event_hash: "a".repeat(64), calculated_event_hash: "a".repeat(64),
      }],
      next_before_event_id: null,
      chain_head: { last_chain_position: 1, last_event_hash: "a".repeat(64) },
      verification_scope: "Synthetic browser fixture.",
      returned: 1, limit: 100,
    }),
  }));

  await page.goto("/admin/audit");
  await expect(page.getByRole("heading", { name: "Administrator audit log" })).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("invalid identity, metadata or hash fields");
  await expect(page.getByText("test_action")).toHaveCount(0);
  await expect(page.getByText("Page integrity")).toBeVisible();
});


test("administrator invitations reject malformed records before rendering", async ({ page }) => {
  const now = Math.floor(Date.now() / 1000);
  const userId = "44444444-4444-4444-8444-444444444444";
  const user = {
    id: userId, aud: "authenticated", role: "authenticated",
    email: "admin@example.test",
    app_metadata: { provider: "email", providers: ["email"], heatadapt_roles: ["platform_admin"] },
    user_metadata: {},
    created_at: new Date(now * 1000).toISOString(),
    updated_at: new Date(now * 1000).toISOString(),
  };
  const encode = value => Buffer.from(JSON.stringify(value)).toString("base64url");
  const accessToken = `${encode({ alg: "HS256", typ: "JWT" })}.${encode({
    sub: userId, aud: "authenticated", role: "authenticated",
    exp: now + 3600, iat: now, aal: "aal1",
  })}.mock-signature`;
  await page.addInitScript(session => {
    window.sessionStorage.setItem("uhi-supabase-auth", JSON.stringify(session));
  }, {
    access_token: accessToken, token_type: "bearer", expires_in: 3600,
    expires_at: now + 3600, refresh_token: "mock-refresh-token", user,
  });
  await page.route("**/auth/v1/user*", route => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(user),
  }));
  await page.route("**/api/v1/admin/mfa/status", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      required: true, aal: "aal1", aal2_verified: false,
      has_verified_factor: false, verified_factor_types: [], factor_count: 0,
      unverified_factors: [], ready: false,
      next_step: "Enroll and verify an MFA factor.",
    }),
  }));
  await page.route("**/api/v1/admin/invitations**", route => {
    if (route.request().method() !== "GET") return route.continue();
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        invitations: [{
          invitation_id: "invalid-id",
          email: "reviewer@example.test",
          assigned_roles: ["platform_admin"],
          status: "unknown",
        }],
        has_more: false,
        next_before_created_at: null,
      }),
    });
  });

  await page.goto("/admin/invitations");
  await expect(page.getByRole("heading", { name: "Invitation management" })).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("Invitation record 1 has invalid identity, status or audit fields.");
  await expect(page.getByText("reviewer@example.test")).toHaveCount(0);
});
