---
title: "Why AI Agents Need Postconditions"
slug: why-ai-agents-need-postconditions
description: "How can an agent tell whether a correction reached the public page?"
deck: "My publishing bot can send a success message while the old article is still live. I wanted to know what an agent could safely infer from that message."
date: 2026-12-18
type: Technical Note
minutes: 6
tags: [AI Agents, Software Correctness, Python, Distributed Systems]
social_image: /assets/social-preview/why-ai-agents-need-postconditions.png
cta_title: "What does your automation verify?"
cta_body: "I help teams investigate unreliable Python workflows and design checks around the results their users depend on."
cta_subject: "Workflow verification"
---

# Why AI Agents Need Postconditions

“Daily Insights published ✅”

My bot sends me that message on Telegram along with a link. When I tap it, I do the one thing the notification handler never does. I open the public page.

In my [last article](../using-git-as-an-atomic-publication-boundary/), I explained how the publisher puts the article and its cover image into a single Git commit. That tells me which files a build gets when it checks out the commit. It leaves me guessing which build a reader just saw.

<figure class="article-diagram">
<img src="../../assets/social-preview/why-ai-agents-need-postconditions.png" alt="GitHub has accepted the commit and PostgreSQL records publication. The public revision remains unverified." />
<figcaption style="margin-top:8px;font-size:.84em;color:#65635e;line-height:1.5">Figure 1. A successful run can leave the public revision unchecked. The deployment may still be in progress.</figcaption>
</figure>

## What triggers the message?

A human selects a cover image for an AI-generated briefing. The backend checks that the selection belongs to the current set of candidates. It prepares the Markdown and WebP image, then submits them together to GitHub. In production, the approval handler also asks the publisher to mark the run as published in PostgreSQL.

Here's the relevant part of the notification code, with the URL construction shortened.

<pre style="background:#20242c;color:#f8f8f2"><code class="language-python"><span style="color: #66D9EF">if</span> <span style="color: #F8F8F2">result</span><span style="color: #FF4689">.</span><span style="color: #F8F8F2">get(</span><span style="color: #E6DB74">"marked_published"</span><span style="color: #F8F8F2">):</span>
    <span style="color: #F8F8F2">public_url</span> <span style="color: #FF4689">=</span> <span style="color: #E6DB74">f"{</span><span style="color: #F8F8F2">site</span><span style="color: #E6DB74">}/insights/{</span><span style="color: #F8F8F2">result[</span><span style="color: #E6DB74">'slug'</span><span style="color: #F8F8F2">]</span><span style="color: #E6DB74">}"</span>
    <span style="color: #F8F8F2">text_value</span> <span style="color: #FF4689">=</span> <span style="color: #F8F8F2">(</span>
        <span style="color: #E6DB74">"Daily Insights published ✅</span><span style="color: #AE81FF">\n\n</span><span style="color: #E6DB74">"</span>
        <span style="color: #E6DB74">f"{</span><span style="color: #F8F8F2">run</span><span style="color: #FF4689">.</span><span style="color: #F8F8F2">get(</span><span style="color: #E6DB74">'title'</span><span style="color: #F8F8F2">) </span><span style="color: #FF4689">or</span><span style="color: #F8F8F2"> result[</span><span style="color: #E6DB74">'slug'</span><span style="color: #F8F8F2">]</span><span style="color: #E6DB74">}</span><span style="color: #AE81FF">\n</span><span style="color: #E6DB74">"</span>
        <span style="color: #E6DB74">f"{</span><span style="color: #F8F8F2">public_url</span><span style="color: #E6DB74">}"</span>
    <span style="color: #F8F8F2">)</span></code></pre>

I followed `marked_published` back to the publisher. After the database call completes, the publisher copies its `mark_published` argument into the result. I’d been looking for evidence that the page was live. What I found was the option the caller had passed in.

I don’t know of a reader who got a stale page because of this. But if a deployment sat in a queue for ten minutes, I’d get exactly the same message.

The current workflow still has a human approving the cover. Suppose I gave an AI agent access to the publisher as a tool. If I asked it to commit the approved files, the returned commit ID would be a good place to stop. If I asked it to correct a figure on the public site, I’d want it to open the link.

The difference between those requests is the **postcondition**, the claim the agent needs to establish before it reports success.

## What can the publisher promise?

In 1969, C. A. R. Hoare published [An Axiomatic Basis for Computer Programming](https://doi.org/10.1145/363235.363259). A useful way to express a claim about a program today is the **Hoare triple**.

<p style="text-align:center;font:italic 1.55em Georgia,serif;letter-spacing:.07em;margin:1.1em 0">{ P } &nbsp; C &nbsp; { Q }</p>

If *P* holds before command *C* runs and *C* finishes normally, then *Q* must hold afterward. This is called *partial correctness*. Whether *C* always finishes is a separate question.

For a counter, the claim might be as simple as `{count = 7} count := count + 1 {count = 8}`.

Try putting “the corrected article is live” in the slot for *Q*. Even with an approved article and a successful run, the deployment could still be queued. That one possible execution is enough to rule out the claim.

**Design by Contract** gives the caller and the code it calls distinct responsibilities. The caller satisfies the preconditions. The routine guarantees its postconditions on success. An invariant is a rule that must hold at each agreed boundary, such as every time the workflow saves a stable state.

<div class="comparison-table-wrap">
<table class="comparison-table">
<thead><tr><th scope="col">Contract term</th><th scope="col">Publishing example</th></tr></thead>
<tbody>
<tr><td>Precondition</td><td>The selected image belongs to the current approval bundle.</td></tr>
<tr><td>Postcondition</td><td>On success, the returned commit identifies a snapshot containing both prepared files at their intended paths.</td></tr>
<tr><td>Proposed invariant</td><td>Every run marked verified has a matching observation recorded for that same edition.</td></tr>
</tbody>
</table>
</div>

I wrote the guards and tests first. I’m using Hoare’s notation here to examine what they cover. A formal proof of the publisher would require considerably more work.

## The correction a headline check misses

Suppose an editor changes “$5 million” to “$5 billion” in the third paragraph. The title stays the same. So do the date, URL and cover image.

A probe checks the status code, finds the expected headline and loads the image. All three checks pass on the old page.

That’s the first case I’d put in a test suite. **A verifier should catch the difference between “million” and “billion” even when the rest of the page looks right.**

My proposed check starts with a fingerprint of the approved text. A separate probe fetches the public page without signing in and computes a fingerprint from the text it finds there. It also downloads the cover linked from that page.

The Python below compares the two records. Each has a canonical URL and SHA-256 digests for the article body and cover. The caller supplies whatever the probe managed to collect.

<pre style="background:#20242c;color:#f8f8f2"><code class="language-python"><span style="color: #66D9EF">def</span><span style="color: #F8F8F2"> </span><span style="color: #A6E22E">check_edition</span><span style="color: #F8F8F2">(expected,</span> <span style="color: #F8F8F2">observed):</span>
    <span style="color: #F8F8F2">keys</span> <span style="color: #FF4689">=</span> <span style="color: #F8F8F2">(</span><span style="color: #E6DB74">"url"</span><span style="color: #F8F8F2">,</span> <span style="color: #E6DB74">"body_sha256"</span><span style="color: #F8F8F2">,</span> <span style="color: #E6DB74">"cover_sha256"</span><span style="color: #F8F8F2">)</span>
    <span style="color: #66D9EF">if</span> <span style="color: #A6E22E">any</span><span style="color: #F8F8F2">(</span><span style="color: #FF4689">not</span> <span style="color: #F8F8F2">expected</span><span style="color: #FF4689">.</span><span style="color: #F8F8F2">get(k)</span> <span style="color: #66D9EF">for</span> <span style="color: #F8F8F2">k</span> <span style="color: #FF4689">in</span> <span style="color: #F8F8F2">keys):</span>
        <span style="color: #66D9EF">raise</span> <span style="color: #A6E22E">ValueError</span><span style="color: #F8F8F2">(</span><span style="color: #E6DB74">"Incomplete publication target"</span><span style="color: #F8F8F2">)</span>

    <span style="color: #66D9EF">if</span> <span style="color: #F8F8F2">observed</span> <span style="color: #FF4689">is</span> <span style="color: #66D9EF">None</span><span style="color: #F8F8F2">:</span>
        <span style="color: #66D9EF">return</span> <span style="color: #E6DB74">"unknown"</span>

    <span style="color: #66D9EF">for</span> <span style="color: #F8F8F2">key</span> <span style="color: #FF4689">in</span> <span style="color: #F8F8F2">keys:</span>
        <span style="color: #66D9EF">if</span> <span style="color: #FF4689">not</span> <span style="color: #F8F8F2">observed</span><span style="color: #FF4689">.</span><span style="color: #F8F8F2">get(key):</span>
            <span style="color: #66D9EF">return</span> <span style="color: #E6DB74">"unknown"</span>
        <span style="color: #66D9EF">if</span> <span style="color: #F8F8F2">observed[key]</span> <span style="color: #FF4689">!=</span> <span style="color: #F8F8F2">expected[key]:</span>
            <span style="color: #66D9EF">return</span> <span style="color: #E6DB74">"mismatch"</span>

    <span style="color: #66D9EF">return</span> <span style="color: #E6DB74">"verified"</span></code></pre>

There’s a useful postcondition we can defend just by reading this function. Assume ordinary dictionaries with stable string values and a complete target. The only way to reach `return "verified"` is to find a matching, nonempty value for every key.

The order of the checks affects the other two results. A missing URL gives us `unknown` before we even look at the body. With a matching URL and the wrong body, we get `mismatch` even if the cover request timed out.

I’d spend most of my testing time on the code that *supplies* these records. Pass the expected record twice and the function will happily verify an article that nobody fetched.

### What goes into the fingerprint?

Hashing the Markdown file and comparing it with the HTML response would usually produce a mismatch even after a successful deployment. The same paragraph has different markup in each format.

Instead, I’d render the approved source, then extract paragraphs in reading order from both that reference page and the public page. Both sides need the same whitespace rules. I’d keep paragraph boundaries, punctuation and numbers intact. Even a missing decimal point can change the story.

For a site serving the original WebP, I can compare the image bytes directly. If the site resizes images, the reference needs to be the corresponding resized version.

## How long should the agent wait?

The publishing tool can return a commit ID as soon as GitHub accepts the update. At that point, a useful message would be “Committed. Checking the public page.”

<figure class="article-diagram">
<img src="../../assets/diagrams/article15-verification.svg" alt="After recording the commit, fetch the public page and its cover. Record a match. Otherwise check again within the deadline or alert an operator when time runs out." />
<figcaption style="margin-top:8px;font-size:.84em;color:#65635e;line-height:1.5">Figure 2. Proposed verification loop. Only the read is repeated. The original publication stays in place.</figcaption>
</figure>

Suppose the agent has five minutes to verify a correction. With twelve seconds left, even a routine thirty-second request timeout is too long. Each request has to fit inside the remaining time. I’d space out the reads and keep the last observation for whoever investigates a timeout.

<div class="comparison-table-wrap">
<table class="comparison-table">
<thead><tr><th scope="col">Observation</th><th scope="col">What the agent should do</th></tr></thead>
<tbody>
<tr><td>Expected body and cover observed</td><td>Store the edition ID, observation time and digests. Report verification from this probe.</td></tr>
<tr><td>Old body at the correct URL</td><td>Record the mismatch. Check deployment progress and retry the read within budget.</td></tr>
<tr><td>Request timed out</td><td>Keep the result unknown. A timeout alone gives no reason to publish again.</td></tr>
<tr><td>Deadline passed without a match</td><td>Report that verification expired. Include the commit and last observation for investigation.</td></tr>
</tbody>
</table>
</div>

A slow probe can cause trouble even when it gets the right answer. Suppose it starts checking revision 18 just before an editor approves revision 19. Its result belongs to 18. The database update should mark the current edition verified only if 18 is still the target when the write happens.

## The message I’d want to receive

> Verified at 09:42 UTC from the US West probe. The public article body and cover matched approved revision 18.

That’s a proposed message. The location matters because another region may still be serving a cached copy. And matching the approved wording tells me nothing about whether the editor got the dollar amount right.

If a reader tells me the page still says “million,” the original Telegram message gives me a link to try. This one gives me a revision, a time and a place to start looking for the discrepancy.

## Further reading

- [C. A. R. Hoare, An Axiomatic Basis for Computer Programming (1969)](https://doi.org/10.1145/363235.363259)
- [Software Foundations, Hoare Logic](https://softwarefoundations.cis.upenn.edu/plf-current/Hoare.html)
- [Eiffel, Design by Contract and Assertions](https://www.eiffel.org/doc/eiffel/Design_by_Contract_and_Assertions)
