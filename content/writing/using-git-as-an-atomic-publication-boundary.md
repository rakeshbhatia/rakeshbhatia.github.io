---
title: "Using Git as an Atomic Publication Boundary"
slug: using-git-as-an-atomic-publication-boundary
description: "How a Python worker publishes Markdown and a WebP image in one Git commit, and what happens when another writer gets there first."
deck: "A build can start as soon as a branch changes. How do you keep it from picking up an article before its cover image arrives?"
date: 2026-12-16
type: Technical Note
minutes: 5
tags: [Git, Python, Backend Engineering, Concurrency]
social_image: /assets/social-preview/using-git-as-an-atomic-publication-boundary.png
cta_title: "Working on a publishing pipeline?"
cta_body: "I help teams build Python services and troubleshoot data consistency problems across systems."
cta_subject: "Publishing pipeline"
---

# Using Git as an Atomic Publication Boundary

The December 9 edition of a daily news briefing I work on shows up in the frontend repository as a single commit. Its diff lists two files.

<pre style="background:#20242c;color:#f8f8f2"><code class="language-text">src/lib/content/insights/daily-insights-december-9-2026.md
static/images/insights/daily-insights-december-9-2026.webp</code></pre>

On my laptop, I'd stage both files and run `git commit`. The Python worker that publishes the briefing has no checkout of the frontend repository. It has a string of Markdown, some image bytes and access to the GitHub API.

The question is what a build can see between those two uploads.

<figure class="article-diagram">
<img src="../../assets/social-preview/using-git-as-an-atomic-publication-boundary.png" alt="The main branch points to a single publication commit whose snapshot includes the Markdown article and WebP cover." />
<figcaption style="margin-top:8px;font-size:.84em;color:#65635e;line-height:1.5">Figure 1. Both files enter the branch in the same snapshot. The diagram omits the rest of the repository.</figcaption>
</figure>

## Which version will the build see?

Suppose the worker uses GitHub's file contents API to commit the Markdown first. The article is already marked visible and refers to an image under `/images/insights/`. A build that checks out that first commit will look for a file that doesn't exist yet.

Even if the image arrives a millisecond later, the build still has the first commit. Speeding up the second request won't change the contents of the first snapshot.

Uploading the image first would be a reasonable fix for a new article if an unused image were harmless. It gets trickier when correcting an existing edition. Replacing the image at the same URL can pair yesterday's caption with today's correction. I wanted to be able to check out any published revision and get the pair that went together.

## What the worker builds

The backend reads the publication run from PostgreSQL, checks its status and processes the selected image into WebP. It also requires a credit URL. The same slug supplies the image URL in the Markdown and the destination path under `static/`.

From there the publisher works with Git objects. Consider the WebP file. **Where does Git keep its name?**

A **blob** holds the bytes. The filename lives in a **tree**, which is Git's directory listing. A tree can refer to other trees, so the root tree describes the whole project. A **commit** points to that root tree and records its history through its parents. A branch is a movable reference to a commit.

The worker reads the current branch tip and looks up that commit's root tree. Then it creates a blob for each file. The Markdown goes into the JSON request as UTF-8 text. The worker Base64-encodes the WebP for transport. The file in Git still contains the original WebP bytes.

Here's a shortened version of the Python that assembles the request bodies once GitHub has returned the blob IDs. I've left out the HTTP calls and response checks.

<pre style="background:#20242c;color:#f8f8f2"><code class="language-python"><span style="color: #66D9EF">def</span><span style="color: #F8F8F2"> </span><span style="color: #A6E22E">tree_entry</span><span style="color: #F8F8F2">(path,</span> <span style="color: #F8F8F2">blob_sha):</span>
    <span style="color: #66D9EF">return</span> <span style="color: #F8F8F2">{</span>
        <span style="color: #E6DB74">"path"</span><span style="color: #F8F8F2">:</span> <span style="color: #F8F8F2">path,</span>
        <span style="color: #E6DB74">"mode"</span><span style="color: #F8F8F2">:</span> <span style="color: #E6DB74">"100644"</span><span style="color: #F8F8F2">,</span>
        <span style="color: #E6DB74">"type"</span><span style="color: #F8F8F2">:</span> <span style="color: #E6DB74">"blob"</span><span style="color: #F8F8F2">,</span>
        <span style="color: #E6DB74">"sha"</span><span style="color: #F8F8F2">:</span> <span style="color: #F8F8F2">blob_sha,</span>
    <span style="color: #F8F8F2">}</span>

<span style="color: #F8F8F2">tree_payload</span> <span style="color: #FF4689">=</span> <span style="color: #F8F8F2">{</span>
    <span style="color: #E6DB74">"base_tree"</span><span style="color: #F8F8F2">:</span> <span style="color: #F8F8F2">base_tree_sha,</span>
    <span style="color: #E6DB74">"tree"</span><span style="color: #F8F8F2">:</span> <span style="color: #F8F8F2">[</span>
        <span style="color: #F8F8F2">tree_entry(markdown_path,</span> <span style="color: #F8F8F2">markdown_sha),</span>
        <span style="color: #F8F8F2">tree_entry(image_path,</span> <span style="color: #F8F8F2">image_sha),</span>
    <span style="color: #F8F8F2">],</span>
<span style="color: #F8F8F2">}</span></code></pre>

The line I'd look for in code review is `base_tree`. It tells GitHub to start with the existing snapshot and apply these two entries. Without it, the new tree would contain only what we supplied. A commit pointing to that tree could show the rest of the project as deleted.

Why supply a base tree when the next request already names the previous commit?

<pre style="background:#20242c;color:#f8f8f2"><code class="language-python"><span style="color: #959077"># Create a commit using the new tree.</span>
<span style="color: #F8F8F2">commit_payload</span> <span style="color: #FF4689">=</span> <span style="color: #F8F8F2">{</span>
    <span style="color: #E6DB74">"message"</span><span style="color: #F8F8F2">:</span> <span style="color: #F8F8F2">commit_message,</span>
    <span style="color: #E6DB74">"tree"</span><span style="color: #F8F8F2">:</span> <span style="color: #F8F8F2">tree_sha,</span>
    <span style="color: #E6DB74">"parents"</span><span style="color: #F8F8F2">:</span> <span style="color: #F8F8F2">[parent_sha],</span>
<span style="color: #F8F8F2">}</span>

<span style="color: #959077"># After GitHub returns the commit ID, update the branch.</span>
<span style="color: #F8F8F2">ref_payload</span> <span style="color: #FF4689">=</span> <span style="color: #F8F8F2">{</span><span style="color: #E6DB74">"sha"</span><span style="color: #F8F8F2">:</span> <span style="color: #F8F8F2">commit_sha,</span> <span style="color: #E6DB74">"force"</span><span style="color: #F8F8F2">:</span> <span style="color: #66D9EF">False</span><span style="color: #F8F8F2">}</span></code></pre>

The base tree carries the other files forward. The parent records where the commit came from. Git can happily record a child commit that deletes every file in its parent.

At this point the worker has made several requests. Only the last one moves the branch. That's the **atomic publication boundary**. A build that resolves the branch once and checks out that commit sees a complete snapshot. A client that fetches each file separately by branch name can still straddle an update.

## What if another writer gets there first?

Say the worker reads commit A. While it's uploading the image, someone merges an unrelated change and the branch advances to B. Our worker has already based its work on A, so it creates C with A as its parent.

<figure class="article-diagram">
<img src="../../assets/diagrams/article14-diverging-commits.svg" alt="A has two children, B and C. The branch has moved to B. Moving it to C would drop B from the branch history." />
<figcaption style="margin-top:8px;font-size:.84em;color:#65635e;line-height:1.5">Figure 2. History runs downward. B and C share a parent. Moving the branch from B to C would skip the other writer's commit.</figcaption>
</figure>

With `force=False`, GitHub requires a fast-forward. In this example, following C's parents takes you back to A without passing through B. GitHub rejects the update even if the other writer only fixed a typo in the README.

The helper surfaces the error. To try again safely, I'd read B, check the destinations again and rebuild the tree on B. Simply changing C's parent to B while reusing the tree built from A could quietly undo that typo fix.

There's a smaller race in the current implementation, too. By default the publisher checks whether either destination already exists **before** the helper reads the branch tip. If another writer creates the image between those steps, the helper can read that writer's commit as its parent. The update can then fast-forward and still replace the image.

I'd tighten that check by reading the tip first and checking both paths against that exact commit ID. If the branch advances along a competing line of history, the worker can start over with a fresh snapshot. That's a change I'd make to the current code.

## Did it publish?

The answer depends on where the worker stopped.

<div class="comparison-table-wrap">
<table class="comparison-table">
<thead><tr><th scope="col">Last observation</th><th scope="col">What we know</th></tr></thead>
<tbody>
<tr><td>Image upload failed before the branch update</td><td>This attempt hasn't changed the branch. A Markdown blob may already exist.</td></tr>
<tr><td>GitHub rejected the fast-forward</td><td>The proposed commit exists. This update didn't put it on the branch.</td></tr>
<tr><td>The branch update timed out</td><td>The outcome is unknown. Check whether the branch contains the proposed commit before retrying.</td></tr>
<tr><td>GitHub confirmed the update, then the database write failed</td><td>The branch received both files. The run may still appear unpublished.</td></tr>
</tbody>
</table>
</div>

The last row matters because the backend can optionally mark the run as published in PostgreSQL. It does that in a separate transaction after GitHub confirms the branch update. A successful deployment is another step again.

If I were debugging a run stuck in that last state, I'd start with the repository history. I'd find the publication commit and check both paths against the intended edition before repairing the database record. Running the publisher again could just produce a complaint that the files already exist.

When a cover image is missing, the first question I'd ask is **which commit did the build check out?** With both files in the same commit, one ID gives me the exact article and cover image to inspect together.

## Further reading

- [Git Internals — Git Objects](https://git-scm.com/book/en/v2/Git-Internals-Git-Objects)
- [GitHub REST API — Create a tree](https://docs.github.com/en/rest/git/trees#create-a-tree)
- [GitHub REST API — Update a reference](https://docs.github.com/en/rest/git/refs#update-a-reference)
