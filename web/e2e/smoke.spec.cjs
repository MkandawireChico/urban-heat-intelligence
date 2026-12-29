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
    ["/", "Urban heat evidence for Blantyre"],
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
      page.getByRole("heading", { name: "Sign in to access planning workspaces" }),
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


test("platform administrators receive a TOTP enrollment prompt when no verified factor exists", async ({ page }, testInfo) => {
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
  const dialogWidth = await page.locator(".admin-mfa-dialog").evaluate(element => element.getBoundingClientRect().width);
  expect(dialogWidth).toBeGreaterThanOrEqual(343);
  await expect(page.getByAltText("Authenticator setup QR code")).toBeVisible();
  await expect(page.locator(".admin-mfa-secret")).toHaveText("JBSWY3DPEHPK3PXP");
  await expect(page.getByLabel("Authenticator code")).toBeVisible();
  const hasHorizontalOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(hasHorizontalOverflow).toBe(false);
  await page.screenshot({ path: testInfo.outputPath("visual-review-mfa-mobile.png"), fullPage: true });

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.screenshot({ path: testInfo.outputPath("visual-review-mfa-desktop.png"), fullPage: true });
  await page.getByRole("button", { name: "Close MFA setup" }).click();

  await page.route("**/api/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v1/admin/mfa/status") {
      await route.fulfill({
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
      });
      return;
    }
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ detail: "CI fixture: administrator API data is intentionally unavailable" }),
    });
  });

  const adminPages = [
    ["/admin/reviewers", "Reviewer access management", "visual-review-admin-reviewers.png"],
    ["/admin/invitations", "Invitation management", "visual-review-admin-invitations.png"],
    ["/admin/governance", "Recovery & administrator succession", "visual-review-admin-governance.png"],
    ["/admin/audit", "Administrator audit workspace", "visual-review-admin-audit.png"],
    ["/admin/datasets", "Dataset storage", "visual-review-admin-datasets.png"],
  ];
  for (const [path, heading, filename] of adminPages) {
    await page.goto(path);
    await expect(page.locator("h1")).toHaveText(heading);
    await expect(page.locator(".auth-avatar")).toBeVisible();
    if (path !== "/admin/datasets") {
      await expect(page.getByText(/CI fixture/)).toHaveCount(0);
    }
    if (path === "/admin/reviewers") {
      await expect(page.getByText("No accounts on this page match the filter.")).toHaveCount(0);
      await expect(page.getByText(/Page 1 · 0 accounts on this page/)).toHaveCount(0);
    }
    if (path === "/admin/audit") {
      await expect(page.getByText("No events match the current page filters.")).toHaveCount(0);
      await expect(page.getByText("Audit events are unavailable. Retry after the service recovers.")).toBeVisible();
      await expect(page.locator(".admin-audit-summary > div:nth-child(2) strong")).toHaveText("Unavailable");
      await expect(page.locator(".admin-audit-summary > div:nth-child(4) strong")).toHaveText("Unavailable");
    }
    if (path === "/admin/invitations") {
      await expect(page.getByText("No invitations on this page.")).toHaveCount(0);
      await expect(page.getByText("Unavailable")).toBeVisible();
    }
    if (path === "/admin/governance") {
      await expect(page.getByText("No succession requests recorded.")).toHaveCount(0);
      await expect(page.getByText("No recovery requests recorded.")).toHaveCount(0);
      await expect(page.getByText("Succession records are unavailable until the governance service recovers.")).toBeVisible();
      await expect(page.getByText("Recovery records are unavailable until the governance service recovers.")).toBeVisible();
    }
    await page.screenshot({ path: testInfo.outputPath(filename), fullPage: true });
  }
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
    ["/", "Urban heat evidence for Blantyre"],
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
        page.getByRole("heading", { name: "Sign in to access planning workspaces" }),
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

test("captures desktop and mobile visual review screenshots", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Urban heat evidence for Blantyre", exact: true })).toBeVisible();
  const dashboardMapToolbar = page.locator(".map-panel .map-toolbar");
  await expect(dashboardMapToolbar).toBeVisible();
  const mapToolbarOverflow = await dashboardMapToolbar.evaluate(element => element.scrollWidth - element.clientWidth);
  expect(mapToolbarOverflow).toBeLessThanOrEqual(1);
  await page.screenshot({ path: testInfo.outputPath("visual-review-dashboard-desktop.png"), fullPage: true });

  await page.setViewportSize({ width: 375, height: 812 });
  await page.reload();
  await expect(page.getByRole("heading", { name: "Urban heat evidence for Blantyre", exact: true })).toBeVisible();
  const mobileMapToolbarOverflow = await dashboardMapToolbar.evaluate(element => element.scrollWidth - element.clientWidth);
  expect(mobileMapToolbarOverflow).toBeLessThanOrEqual(1);
  const exportButton = page.getByRole("button", { name: "Export report" });
  await expect(exportButton).toBeVisible();
  await expect(exportButton).toBeDisabled();
  const exportButtonStyle = await exportButton.evaluate(element => ({
    fontSize: Number.parseFloat(getComputedStyle(element).fontSize),
    width: element.getBoundingClientRect().width,
  }));
  expect(exportButtonStyle.fontSize).toBeGreaterThanOrEqual(11);
  expect(exportButtonStyle.width).toBeLessThan(240);
  await page.screenshot({ path: testInfo.outputPath("visual-review-dashboard-mobile.png"), fullPage: true });
  const mobileMenu = page.getByRole("button", { name: "Open navigation" });
  await mobileMenu.click();
  await expect(mobileMenu).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByRole("navigation", { name: "Main navigation" })).toBeVisible();
  await expect(page.locator(".sidebar")).toHaveCSS("transform", "matrix(1, 0, 0, 1, 0, 0)");
  const mobileNavigationLayout = await page.evaluate(() => {
    const sidebar = document.querySelector(".sidebar");
    const bounds = sidebar?.getBoundingClientRect();
    return {
      scrollX: window.scrollX,
      documentWidth: document.documentElement.scrollWidth,
      viewportWidth: document.documentElement.clientWidth,
      sidebarLeft: bounds?.left ?? null,
      sidebarWidth: bounds?.width ?? 0,
    };
  });
  expect(mobileNavigationLayout.scrollX).toBe(0);
  expect(mobileNavigationLayout.documentWidth).toBeLessThanOrEqual(mobileNavigationLayout.viewportWidth);
  expect(mobileNavigationLayout.sidebarLeft).toBe(0);
  expect(mobileNavigationLayout.sidebarWidth).toBeGreaterThanOrEqual(240);
  await page.screenshot({ path: testInfo.outputPath("visual-review-mobile-navigation.png"), fullPage: true });

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/heat-exposure");
  await expect(page.getByRole("heading", { name: "Heat & exposure", exact: true })).toBeVisible();
  await expect(page.locator(".map-panel")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("visual-review-heat-workspace.png"), fullPage: true });

  await page.goto("/methodology");
  await expect(page.getByRole("heading", { name: "Methodology", exact: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("visual-review-methodology.png"), fullPage: true });

  const publicReviewPages = [
    ["/population", "Population analysis", "visual-review-population.png"],
    ["/wards", "Planning-area profiles", "visual-review-area-profiles.png"],
    ["/integrated-indicators", "Integrated indicators", "visual-review-integrated-indicators.png"],
    ["/evidence", "Evidence library", "visual-review-evidence.png"],
    ["/data", "Data sources", "visual-review-data-sources.png"],
  ];
  for (const [path, heading, filename] of publicReviewPages) {
    await page.goto(path);
    await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
    if (path === "/wards") {
      await expect(page.locator(".ward-state, .ward-workspace")).toBeVisible();
    }
    if (path === "/population") {
      await expect(page.locator(".spatial-screening-state strong")).toHaveText("Population data not loaded");
      await expect(page.locator(".spatial-screening-workbench")).toHaveAttribute("aria-busy", "false");
      await expect(page.getByRole("button", { name: "Retry data connection" })).toBeVisible();
      await expect(page.getByText("Export area dataset (CSV)")).toHaveCount(0);
    }
    if (path === "/integrated-indicators") {
      const unavailable = page.getByRole("heading", { name: "Integrated indicator workspace unavailable", exact: true });
      const explorer = page.getByRole("heading", { name: "Planning-area spatial explorer", exact: true });
      await expect(unavailable.or(explorer)).toBeVisible();
      if (await explorer.isVisible()) {
        await expect(page.getByRole("heading", { name: "Sentinel-3 morning land-surface temperature", exact: true })).toBeVisible();
        await expect(page.getByText("Select a planning area to inspect its source values. Grey areas indicate a missing value for the selected indicator.")).toBeVisible();
        const firstArea = page.locator(".integrated-map path[role='button']").first();
        if (await firstArea.count()) {
          await firstArea.focus();
          await page.keyboard.press("Enter");
          await expect(firstArea).toHaveAttribute("aria-pressed", "true");
        }
      }
      await expect(page.getByRole("heading", { name: "Cross-indicator evidence alignment", exact: true })).toBeVisible();
    }
    if (path === "/evidence") {
      await expect(page.locator(".evidence-state, .evidence-library")).toBeVisible();
      await expect(page.locator(".evidence-state strong")).toHaveText("Evidence service unavailable");
      await expect(page.getByRole("button", { name: "Retry evidence register" })).toBeVisible();
    }
    if (path === "/data") {
      await expect(page.getByRole("heading", { name: "Upload raster and tabular data", exact: true })).toBeVisible();
      await expect(page.getByText("Workflow status describes recorded acquisition and review steps. A verified source record does not, by itself, certify scientific fitness or support a heat-risk conclusion.")).toBeVisible();
      await expect(page.locator(".dataset-register-heading .dataset-total")).toContainText("Unavailable");
      await expect(page.getByText("Showing 0 of 0 sources")).toHaveCount(0);
    }
    await page.screenshot({ path: testInfo.outputPath(filename), fullPage: true });
  }
});

test("captures the authenticated account shell and adaptation workspace", async ({ page }, testInfo) => {
  const now = Math.floor(Date.now() / 1000);
  const userId = "55555555-5555-4555-8555-555555555555";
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

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/adaptation");
  await expect(page.getByRole("heading", { name: "Adaptation options", exact: true })).toBeVisible();
  await expect(page.locator(".auth-avatar")).toHaveText("R");
  await expect(page.locator(".auth-account strong")).toHaveText("reviewer@example.test");
  await expect(page.locator(".auth-account span")).toContainText("artifact_reviewer");
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("visual-review-authenticated-adaptation.png"), fullPage: true });

  await page.setViewportSize({ width: 375, height: 812 });
  await page.reload();
  await expect(page.getByRole("heading", { name: "Adaptation options", exact: true })).toBeVisible();
  await expect(page.locator(".auth-avatar")).toBeVisible();
  const headerOverflow = await page.locator(".topbar").evaluate(element => element.scrollWidth - element.clientWidth);
  expect(headerOverflow).toBeLessThanOrEqual(1);
  await page.screenshot({ path: testInfo.outputPath("visual-review-authenticated-mobile.png"), fullPage: true });

  await page.setViewportSize({ width: 1440, height: 1000 });
  const planningPages = [
    ["/scenarios", "Scenario analysis", "visual-review-scenarios.png"],
    ["/equity", "Equity assessment", "visual-review-equity.png"],
    ["/decisions", "Decision register", "visual-review-decisions.png"],
    ["/monitoring", "Intervention monitoring", "visual-review-monitoring.png"],
  ];
  for (const [path, heading, filename] of planningPages) {
    await page.goto(path);
    await expect(page.locator("h1")).toHaveText(heading);
    await expect(page.locator(".auth-avatar")).toBeVisible();
    if (path === "/decisions") {
      await expect(page.getByText("\\n", { exact: true })).toHaveCount(0);
    }
    await page.screenshot({ path: testInfo.outputPath(filename), fullPage: true });
  }
});
