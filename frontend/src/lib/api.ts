/* Where the FastAPI backend lives. Set NEXT_PUBLIC_API_URL in production. */
export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
