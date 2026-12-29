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

test("dashboard and integrated indicators show Sentinel-3 as coarse review-required context", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Areas with Sentinel-3 LST")).toBeVisible();
  await expect(page.getByText("11 scenes · Sep–Oct 2025")).toBeVisible();
  await expect(page.getByText("Screening publication held")).toBeVisible();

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
