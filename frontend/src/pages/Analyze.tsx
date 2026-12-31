import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "../services/api";

const tabs = ["Article", "URL", "Claim", "Image"] as const;
const field = "w-full rounded-sm border border-rule bg-panel p-3 text-sm";

export default function Analyze() {
  const nav = useNavigate();
  const [tab, setTab] = useState<(typeof tabs)[number]>("Claim");
  const [claim, setClaim] = useState("");
  const [headline, setHeadline] = useState("");
  const [text, setText] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [articleUrl, setArticleUrl] = useState("");
  const [image, setImage] = useState<File | null>(null);

  const run = useMutation({
    mutationFn: () => {
      if (tab === "Claim") return api.analyzeClaim(claim);
      if (tab === "URL") return api.analyzeUrl(articleUrl.trim());
      if (tab === "Image" && image) return api.analyzeImage(image);
      return api.analyzeArticle({ headline: headline || undefined, text, source_url: sourceUrl || undefined });
    },
    onSuccess: (a) => nav(`/analysis/${a.analysis_id}`),
  });

  const ready = tab === "Claim"
    ? claim.trim().length >= 5
    : tab === "URL"
      ? articleUrl.trim().length > 0
      : tab === "Image"
        ? image !== null
        : text.trim().length > 0;
  return (
    <div className="max-w-2xl">
      <h1 className="text-3xl font-medium">Analyze</h1>
      <p className="mt-2 text-sm text-muted">Enter one claim or paste an article. Then check each extracted claim against retrieved sources to get an evidence-based result.</p>
      <div role="tablist" className="mt-5 flex gap-1 border-b border-rule">
        {tabs.map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
            className={`px-3 py-2 text-sm ${tab === t ? "border-b-2 border-signal font-medium" : "text-muted"}`}>{t}</button>
        ))}
      </div>
      <form className="mt-5 space-y-3" onSubmit={(e) => { e.preventDefault(); if (ready) run.mutate(); }}>
        {tab === "Claim" && (
          <textarea aria-label="Factual claim" rows={4} value={claim} onChange={(e) => setClaim(e.target.value)}
            placeholder="Enter a factual claim…" className={field} />
        )}
        {tab === "Article" && (
          <>
            <input aria-label="Headline" value={headline} onChange={(e) => setHeadline(e.target.value)} placeholder="Headline (optional)" className={field} />
            <textarea aria-label="Article text" rows={10} value={text} onChange={(e) => setText(e.target.value)} placeholder="Paste the article text…" className={field} />
            <input aria-label="Source URL" value={sourceUrl} onChange={(e) => setSourceUrl(e.target.value)} placeholder="Source URL (optional, not fetched)" className={field} />
          </>
        )}
        {tab === "URL" && (
          <>
            <input aria-label="Article URL" type="url" inputMode="url" required value={articleUrl}
              onChange={(e) => setArticleUrl(e.target.value)} placeholder="https://example.com/article" className={field} />
            <p className="text-sm text-muted">Public HTTP and HTTPS article pages only. Private network addresses are blocked; pages are limited to 4 MB.</p>
          </>
        )}
        {tab === "Image" && (
          <>
            <label className="block text-sm text-muted" htmlFor="article-image">Upload a screenshot or article image (PNG, JPEG, or WebP; max 8 MB)</label>
            <input id="article-image" aria-label="Article image" type="file" accept="image/png,image/jpeg,image/webp"
              onChange={(e) => setImage(e.target.files?.[0] ?? null)} className={field} />
            {image && <p className="text-sm text-muted">Selected: {image.name}</p>}
            <p className="text-sm text-muted">Image text extraction uses the local Tesseract OCR engine installed on the backend.</p>
          </>
        )}
        {(tab === "Claim" || tab === "Article" || tab === "URL" || tab === "Image") && (
          <button type="submit" disabled={!ready || run.isPending}
            className="rounded-sm bg-signal px-4 py-2 text-sm font-medium text-paper disabled:cursor-not-allowed disabled:opacity-40">
            {run.isPending ? "Analyzing…" : tab === "Claim" ? "Analyze claim" : tab === "URL" ? "Fetch and analyze" : tab === "Image" ? "Extract text and analyze" : "Analyze article"}
          </button>
        )}
        {run.isError && <p role="alert" className="text-sm text-verdict-refuted">{run.error.message}</p>}
      </form>
    </div>
  );
}
