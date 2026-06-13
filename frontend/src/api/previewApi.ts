import type { GateReview, PreviewRequest, PreviewResponse } from "../types/preview";

interface PreviewApiResponse {
  ok: boolean;
  preview?: PreviewResponse;
  code?: string;
  error?: string;
  review?: GateReview;
}

export class PreviewGateError extends Error {
  code: string;
  review: GateReview | null;

  constructor(message: string, code: string, review: GateReview | null) {
    super(message);
    this.name = "PreviewGateError";
    this.code = code;
    this.review = review;
  }
}

export async function generatePreview(payload: PreviewRequest): Promise<PreviewResponse> {
  const response = await fetch("/api/v2/preview", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  const data = (await response.json().catch(() => null)) as PreviewApiResponse | null;

  if (!response.ok || !data?.ok || !data.preview) {
    const message = data?.error || `Preview request failed with status ${response.status}`;
    if (data?.code === "NOT_FEASIBLE" || data?.code === "NEEDS_CONFIRMATION") {
      throw new PreviewGateError(message, data.code, data.review || null);
    }
    throw new Error(message);
  }

  return data.preview;
}
