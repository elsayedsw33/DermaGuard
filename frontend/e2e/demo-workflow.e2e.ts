import { readFileSync } from "node:fs";
import { env } from "node:process";
import { fileURLToPath } from "node:url";
import { parseEnv } from "node:util";
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

import type { components } from "../src/api/generated";

const demoDefaults = parseEnv(
  readFileSync(new URL("../../backend/.env.example", import.meta.url), "utf8"),
);
const reviewComment = "D4.1 synthetic workflow verification.";
const testPhoto = fileURLToPath(
  new URL(
    "../../docs/demo/images/synthetic-lesion-example-02.png",
    import.meta.url,
  ),
);

function demoCredential(
  name: "DEMO_CLINICIAN_EMAIL" | "DEMO_CLINICIAN_PASSWORD",
) {
  const value = env[name] ?? demoDefaults[name];
  if (!value) throw new Error(`Set ${name} for the local demo clinician.`);
  return value;
}

async function enterDemoCredentials(page: Page) {
  await page
    .getByLabel("Demo account email", { exact: true })
    .fill(demoCredential("DEMO_CLINICIAN_EMAIL"));
  await page
    .getByLabel("Password", { exact: true })
    .fill(demoCredential("DEMO_CLINICIAN_PASSWORD"));
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}

async function signIn(page: Page) {
  await expect(page.getByRole("heading", { name: "Case history" })).toHaveCount(
    0,
  );
  await enterDemoCredentials(page);
  await expect(
    page.getByRole("heading", { name: "Case history" }),
  ).toBeVisible();
}

test("keeps the intake fields aligned with the lesion size hint visible", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/cases");
  await signIn(page);
  await page.getByRole("button", { name: "New case", exact: true }).click();

  const controls = [
    page.getByRole("spinbutton", { name: "Age", exact: true }),
    page.getByRole("combobox", { name: "Sex", exact: true }),
    page.getByRole("spinbutton", { name: /^Lesion size/ }),
  ];
  const boxes = await Promise.all(
    controls.map(async (control) => {
      await expect(control).toBeVisible();
      return await control.evaluate((element) => {
        const { top, bottom } = element.getBoundingClientRect();
        return { top, bottom };
      });
    }),
  );
  for (const box of boxes.slice(1)) {
    expect(Math.abs(box.top - boxes[0].top)).toBeLessThan(1);
    expect(Math.abs(box.bottom - boxes[0].bottom)).toBeLessThan(1);
  }
  await expect(
    page.getByRole("combobox", { name: "Patient name", exact: true }),
  ).toHaveAccessibleDescription(/fictional patient by name/);
});

test("a clinician uploads a synthetic photo, saves a visit, and reviews the result", async ({
  page,
}) => {
  await test.step("Sign in as the seeded clinician", async () => {
    await page.goto("/cases");
    await signIn(page);
    await expect(
      page.getByRole("columnheader", { name: "Patient name" }),
    ).toBeVisible();
  });

  const caseId =
    await test.step("Upload an image and record its visit", async () => {
      await page.getByRole("button", { name: "New case", exact: true }).click();
      await page
        .getByRole("combobox", { name: "Patient name" })
        .selectOption({ label: "Omar Selim" });
      await expect(
        page.getByText(/The classifiers use the image only/),
      ).toBeVisible();
      await page.getByRole("radio", { name: "Upload a photo" }).check();
      await page.getByLabel("Photo file").setInputFiles(testPhoto);
      await page.getByLabel("Visit date").fill("2026-01-08");
      await page.getByLabel("Examining doctor").fill("Dr. Demo");
      await page.getByRole("spinbutton", { name: "Age" }).fill("37");

      const submission = page.waitForResponse(
        (response) =>
          response.request().method() === "POST" &&
          new URL(response.url()).pathname === "/api/v1/demo/cases/photo",
      );
      await page
        .getByRole("button", { name: "Save case", exact: true })
        .click();
      const response = await submission;
      expect(response.status()).toBe(201);
      const created: components["schemas"]["CaseSummary"] =
        await response.json();
      expect(created.status).toBe("processing");
      await expect(
        page.getByText("Case saved and queued for processing.", {
          exact: true,
        }),
      ).toBeVisible();
      return created.id;
    });

  const reference = caseId.slice(0, 8).toUpperCase();
  const caseLink = page.locator(`a[href="/cases?case=${caseId}"]`);
  const modelOutput = page.getByRole("region", { name: "Model output" });
  const review = page.getByRole("region", { name: "Clinician review" });
  const originalOutput =
    await test.step("Wait for the local worker and verify the result", async () => {
      await expect(caseLink).toHaveAttribute("href", `/cases?case=${caseId}`);
      await caseLink.click();
      await expect(
        page.getByRole("heading", { name: "Case results" }),
      ).toBeVisible();
      await expect(
        page.getByText("AI suggestion — requires clinician confirmation.", {
          exact: true,
        }),
      ).toBeVisible();

      const binaryStage = modelOutput.getByRole("heading", {
        name: "Malignancy stage",
      });
      const predictionFailed = modelOutput.getByText(
        "Processing failed for this case.",
        { exact: true },
      );
      await expect(binaryStage.or(predictionFailed)).toBeVisible({
        timeout: 6 * 60_000,
      });
      await expect(predictionFailed).toHaveCount(0);
      await expect(
        modelOutput.getByText(/raw, uncalibrated model scores/),
      ).toBeVisible();
      await expect(
        modelOutput.getByText(/Clinical performance is unverified/),
      ).toBeVisible();
      await expect(
        modelOutput.getByRole("heading", { name: "Lesion type stage" }),
      ).toBeVisible();
      await expect(
        modelOutput.getByText("Uncertainty flag", { exact: false }),
      ).toBeVisible();
      await expect(
        modelOutput.getByText(/^Model version /).first(),
      ).toBeVisible();

      const image = page.getByRole("img", {
        name: "Original synthetic case image",
      });
      await expect(image).toBeVisible();
      await expect
        .poll(() =>
          image.evaluate(
            (element) => (element as HTMLImageElement).naturalWidth,
          ),
        )
        .toBeGreaterThan(0);
      return await modelOutput.innerText();
    });

  await test.step("Save a separate clinician decision", async () => {
    await expect(
      review.getByText(/a practice decision for a synthetic case/),
    ).toBeVisible();
    await review
      .getByRole("combobox", { name: "Clinician decision" })
      .selectOption("inconclusive");
    await review
      .getByRole("textbox", { name: "Review comments" })
      .fill(reviewComment);
    await review.getByRole("button", { name: "Save clinician review" }).click();
    await expect(
      review.getByText("Mark inconclusive", { exact: true }),
    ).toBeVisible();
    await expect(
      review.getByText(reviewComment, { exact: true }),
    ).toBeVisible();
  });

  await test.step(`Verify saved history for ${caseId} after signing in again`, async () => {
    await page.getByRole("link", { name: "Back to saved cases" }).click();
    await page.getByRole("button", { name: "Sign out" }).click();
    await signIn(page);
    await page
      .getByRole("searchbox", { name: "Search cases" })
      .fill(reference.toLowerCase());
    await page
      .getByRole("combobox", { name: "Status", exact: true })
      .selectOption("reviewed");
    const reviewedRow = page.getByRole("row").filter({ has: caseLink });
    await expect(
      reviewedRow.getByRole("cell", { name: "Reviewed", exact: true }),
    ).toBeVisible();
    await expect(
      reviewedRow.getByRole("link", { name: "Open case for Omar Selim" }),
    ).toBeVisible();
    await caseLink.click();
    const visit = page.getByRole("region", { name: "Visit details" });
    await expect(visit.getByText("Dr. Demo", { exact: true })).toBeVisible();
    await expect(
      visit.getByText("January 8, 2026", { exact: true }),
    ).toBeVisible();
    await expect(
      review.getByText(reviewComment, { exact: true }),
    ).toBeVisible();
    await expect(modelOutput).toHaveText(originalOutput, {
      useInnerText: true,
    });
  });
});

test("legacy Designs links require sign-in before opening Skin", async ({
  page,
}) => {
  await page.goto("/designs/dispatch");
  await expect(page).toHaveURL(/\/cases$/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Skin workspace" }),
  ).toHaveCount(0);
  await signIn(page);
  await expect(
    page.getByRole("heading", { name: "Skin workspace" }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "Designs" })).toHaveCount(0);
});

test("the specialty chooser is shown only while signed in", async ({
  page,
}) => {
  await page.goto("/");
  const chooser = page.getByRole("region", { name: "Choose a specialty" });
  const signInHeading = page.getByRole("heading", { name: "Sign in" });
  await expect(signInHeading).toBeVisible();
  await expect(chooser).toHaveCount(0);
  await enterDemoCredentials(page);
  await expect(chooser.getByRole("link")).toHaveCount(16);
  await expect(chooser.locator("svg.specialty-icon")).toHaveCount(16);
  await expect(signInHeading).toHaveCount(0);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(signInHeading).toBeVisible();
  await expect(chooser).toHaveCount(0);
});

test("specialty workspaces keep named patients and cases separate", async ({
  page,
}) => {
  const patientName = `Noor Example ${Date.now().toString(36)}`;
  await page.goto("/");
  const chooser = page.getByRole("region", { name: "Choose a specialty" });
  await enterDemoCredentials(page);
  await chooser.getByRole("link", { name: "Dental Patient records" }).click();
  await expect(page).toHaveURL(/\/cases\/dental$/);
  await expect(
    page.getByRole("heading", { name: "Case history" }),
  ).toBeVisible();
  await page.getByLabel("Fictional patient name").fill(patientName);
  await page.getByRole("button", { name: "Add patient", exact: true }).click();
  const directory = page.getByRole("region", { name: "Patients" });
  await expect(directory.getByText(patientName, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "New case", exact: true }).click();
  await page
    .getByRole("combobox", { name: "Patient name" })
    .selectOption({ label: patientName });
  await page.getByLabel("Examining doctor").fill("Dr. Example");
  await expect(
    page.getByRole("button", { name: "Upload a photo" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Save case", exact: true }).click();
  const caseLink = page.getByRole("link", {
    name: `Open case for ${patientName}`,
  });
  await expect(caseLink).toBeVisible();
  await caseLink.click();
  await expect(
    page.getByRole("heading", { name: "Case details" }),
  ).toBeVisible();
  await expect(page.getByText("Dr. Example", { exact: true })).toBeVisible();
  const caseQuery = new URL(page.url()).search;
  await page.getByRole("link", { name: "All specialties" }).click();
  await chooser.getByRole("link", { name: "Brain Patient records" }).click();
  await expect(
    page.getByRole("heading", { name: "Brain workspace" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Case history" }),
  ).toBeVisible();
  await expect(page.getByText(patientName, { exact: true })).toHaveCount(0);
  await page.goto(`/cases/brain_mri${caseQuery}`);
  await enterDemoCredentials(page);
  await expect(page.getByRole("alert")).toHaveText("This case is unavailable.");
});
