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
