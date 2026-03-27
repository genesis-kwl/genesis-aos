# Dimsum GoGo / Jackson AI — UNDERSTAND Report

**Date:** 2026-03-26
**Source:** ~/CoreAOS/knowledge/clients/jackson_ai.json + dispatch_results (ch_d539f0c7, ch_264558e5, ch_06fd021e, ch_c2529424)

---

## 1. Client Summary

| Field | Detail |
|-------|--------|
| **Client** | Jackson — restaurant manager at Dim Sum Go Go |
| **Business** | Michelin Bib Gourmand dim sum restaurant, 5 East Broadway, Chinatown NYC |
| **Owner** | Veronica Leung |
| **Contact** | jackson@dimsumgogonyc.com |
| **Capacity** | 60-seat dining room, 80-seat private room |
| **Notable** | Caters for Martha Stewart events |
| **Status** | Prospect (demo stage, not yet paying) |
| **Current Tools** | ChatGPT (daily user) |

---

## 2. The Problem

Jackson uses ChatGPT daily but it doesn't know his business: wrong prices, wrong menu items, wrong voice. He spends **5-8 hours/week** on:
- Review replies (Yelp, Google)
- Catering quotes
- Vendor/staff/customer emails
- Social media responses

Pain points:
- ~40% of reviews go unanswered
- Per-location pricing logic changes by time of day and party size
- One pricing error on a 40-person catering event = hundreds lost
- Allergen hallucinations = legal liability

---

## 3. The Solution (Jackson AI)

Custom AI assistant loaded with Dim Sum Go Go's actual:
- Menus and per-location pricing rules (vary by location, time of day, party size)
- Catering packages
- Business hours, staff info, vendor contacts
- Jackson's real voice/tone

All drafts require Jackson's approval before sending. Nothing goes out without sign-off.

---

## 4. Business Model

- **2-week free pilot** to prove value
- **Starter:** $199/month
- **Growth:** $399/month
- **ROI:** Saves ~$860/month in manager time at $40/hr — net positive even at $399

---

## 5. What Was Already Built (archived to LaCie)

Previously at `~/genesis-pro/workspace/jackson-restaurant/`, now archived:
- AI engine with classifier, pricing engine, context builder, response generator
- Full knowledge base (menus, pricing rules, catering packages, hours, staff, vendors, voice, style guide)
- Working web demo/simulator (pitch.html, demo.html)
- Telegram bot basics (bot: `@Dimsum_gogo_bot`)
- Product discovery analysis (10k+ words, Cagan framework)
- Proposal document
- Demo video (video_v2)

**Note:** All build artifacts are on LaCie external drive only. Nothing remains locally except the client record at `~/CoreAOS/knowledge/clients/jackson_ai.json`.

---

## 6. The 9 Critical Gaps

| # | Gap | Severity | Category |
|---|-----|----------|----------|
| 1 | **No real channel integrations** (Google Reviews, Yelp, Gmail, Instagram) | Critical | Integration |
| 2 | **No production hosting** (localhost only) | Critical | Infrastructure |
| 3 | **No authentication / user accounts** | Critical | Security |
| 4 | **No approval workflow** for Jackson to review drafts before sending | Critical | Core UX |
| 5 | **No billing system** | Blocking (for paid) | Revenue |
| 6 | **No monitoring / error tracking** | High | Ops |
| 7 | **Guardrails researched but not implemented** (allergen safety, hallucination prevention) | High | Safety |
| 8 | **Single-tenant architecture** | Blocking (for customer #2) | Scale |
| 9 | **No legal framework** (ToS, privacy policy) | Blocking (for paid) | Legal |

### Critical Path for Pilot
Gaps 1 (channel integrations) and 4 (approval workflow) are the minimum to run a credible 2-week pilot. Jackson needs to review and approve drafts from his phone while on the restaurant floor — Telegram integration is the delivery mechanism.

---

## 7. Competitive Landscape

- **Most dangerous:** Reviewly.ai ($39.99/month, template-based, Google Reviews only)
- **Our edge:** Multi-channel, real voice matching, catering pricing engine, relationship depth that increases switching costs over time

---

## 8. Pilot Success Metrics

| Metric | Target |
|--------|--------|
| Time saved | 3-5 hrs/week |
| Draft approval rate (no edits) | >70% |
| Review response rate | 100% (up from ~30%) |
| Review response time | <4 hours (down from 2-5 days) |
| Catering quote accuracy | 100% |
| Pricing errors | Zero |

---

## 9. Resume Criteria

Project resumes when:
1. Jackson confirms interest after demo review
2. Scope and pricing agreed

---

## 10. Current State

- **Client status:** Prospect, awaiting demo review
- **Build artifacts:** Archived on LaCie (not accessible without external drive)
- **Active references:** Only `~/CoreAOS/knowledge/clients/jackson_ai.json` remains local
- **No local code to build on** — any restart requires either retrieving from LaCie or rebuilding
