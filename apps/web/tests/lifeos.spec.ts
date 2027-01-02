import { test, expect } from "@playwright/test";
async function login(page: import("@playwright/test").Page, email: string) {
  await page.goto("/");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill("synthetic-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Your money at a glance" }),
  ).toBeVisible();
}
test("real gateway + UI: finance, missing data, workspace switch, session memory", async ({
  page,
}) => {
  await login(page, "finance@example.com");
  await page.getByLabel("Reporting month").fill("2026-01");
  await expect(
    page.getByText("$4,200.00", { exact: true }).first(),
  ).toBeVisible();
  await expect(page.getByText("Groceries", { exact: true })).toBeVisible();
  await expect(page.getByText("$374.50", { exact: true })).toBeVisible();
  await expect(page.getByText("$0.00", { exact: true })).toBeVisible();
  await page.getByLabel("Reporting month").fill("2026-02");
  await expect(
    page.getByText(/missing evidence, not zero spending/),
  ).toBeVisible();
  await expect(page.getByText("$4,200.00", { exact: true })).toHaveCount(0);
  await page
    .getByLabel("Workspace", { exact: true })
    .selectOption({ label: "Other workspace" });
  await expect(page.getByLabel("Account", { exact: true })).toHaveValue(
    "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
  );
  await page.getByRole("button", { name: "Data library" }).click();
  await expect(page.getByText("Second account", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("cell", { name: "Synthetic policy" }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => [localStorage.length, sessionStorage.length]),
  ).toEqual([0, 0]);
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Welcome back" }),
  ).toBeVisible();
});
test("assistant: persisted clarification, citations, conflict refresh and no evidence replay", async ({
  page,
}) => {
  await login(page, "assistant@example.com");
  await page.getByRole("button", { name: "Ask LifeOS" }).click();
  await page.getByRole("button", { name: "New conversation" }).click();
  await page
    .getByLabel("Question", { exact: true })
    .fill("How much did I spend?");
  await page.getByRole("button", { name: "Send question" }).click();
  await expect(
    page.getByText("Which month and year would you like to review?"),
  ).toBeVisible();
  await expect(page.getByText(/Version 1/)).toBeVisible();
  await page.getByLabel("Clarification month").fill("2026-01");
  await page.getByRole("button", { name: "Submit dates" }).click();
  await expect(page.getByText("$1,825.50", { exact: true })).toBeVisible();
  await expect(page.getByText("Citations: [1]")).toBeVisible();
  await page.getByLabel("Question", { exact: true }).fill("simulate conflict");
  await page.getByRole("button", { name: "Send question" }).click();
  await expect(
    page.getByText(/Conversation state was refreshed/),
  ).toBeVisible();
  await expect(page.getByText("External committed question")).toBeVisible();
  await expect(page.getByText(/Version 3/)).toBeVisible();
  await page
    .getByLabel("Question", { exact: true })
    .fill("Find information in my documents");
  await page.getByRole("button", { name: "Send question" }).click();
  await expect(page.getByText(/Synthetic document content/)).toBeVisible();
  expect(await page.evaluate(() => "bad" in window)).toBe(false);
  await page.reload();
  await login(page, "assistant@example.com");
  await page.getByRole("button", { name: "Ask LifeOS" }).click();
  await expect(page.getByText(/Version 4/)).toBeVisible();
  await expect(
    page.getByText(/Only turn metadata is stored/).first(),
  ).toBeVisible();
  await expect(page.getByText("$1,825.50", { exact: true })).toHaveCount(0);
});
test("revoked session signs out and phone layout fits", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page, "phone@example.com");
  await page.getByLabel("Reporting month").fill("2026-01");
  await expect(page.getByText("Groceries", { exact: true })).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.getByLabel("Reporting month").fill("2026-03");
  await expect(
    page.getByRole("heading", { name: "Welcome back" }),
  ).toBeVisible();
  await expect(page.getByText(/session expired/)).toBeVisible();
});
