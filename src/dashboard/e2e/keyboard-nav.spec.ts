import { test, expect } from "@playwright/test";

test.describe("Keyboard Navigation", () => {
  test.beforeEach(async ({ page }) => {
    // Set a dev session token so we can access the dashboard
    await page.addInitScript(() => {
      localStorage.setItem("verdis-session-token", "test-token");
    });
    await page.goto("/");
    // Wait for the dashboard to be ready
    await page.waitForSelector('[aria-label="Main navigation"]', {
      timeout: 5000,
    }).catch(() => {
      // Dashboard may not have sidebar on first load without project
    });
  });

  test("Cmd+K opens command palette", async ({ page }) => {
    await page.keyboard.press("Meta+k");
    await expect(
      page.locator('[aria-label="Command palette"]'),
    ).toBeVisible();
  });

  test("Escape closes command palette", async ({ page }) => {
    await page.keyboard.press("Meta+k");
    await expect(
      page.locator('[aria-label="Command palette"]'),
    ).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(
      page.locator('[aria-label="Command palette"]'),
    ).not.toBeVisible();
  });

  test("? opens keyboard help overlay", async ({ page }) => {
    await page.keyboard.press("Shift+/"); // ? key
    await expect(
      page.locator('[aria-label="Keyboard shortcuts"]'),
    ).toBeVisible();
  });

  test("/ focuses search input", async ({ page }) => {
    await page.keyboard.press("/");
    const searchInput = page.locator(
      '[aria-label="Search findings by file path"]',
    );
    await expect(searchInput).toBeFocused();
  });

  test("b toggles sidebar", async ({ page }) => {
    const sidebar = page.locator('[aria-label="Main navigation"]');
    const initiallyVisible = await sidebar.isVisible();
    await page.keyboard.press("b");
    if (initiallyVisible) {
      await expect(sidebar).not.toBeVisible();
    } else {
      await expect(sidebar).toBeVisible();
    }
  });
});
