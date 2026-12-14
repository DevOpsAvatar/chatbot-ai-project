# LinkedIn post, version 2 (contrasts version 1)

Version 1's post stays in `07-linkedin-post.md`. Fill `[AMOUNT]` only with the settled bill. Do not publish before the teardown check passes. Keep it under LinkedIn's 3,000 character limit (this text is 2412 characters).

---

I built an AI chatbot platform on AWS and broke it on purpose. Then I rebuilt it, because my first write-up admitted things I had not proven.

Version 1 (8 Dec): EKS, CloudFront and WAF, a signed-image pipeline with ArgoCD, five break/fix drills. My own report said the load test proved nothing, the threat alarms were never fired, and a bad release kept the pipeline green.

Version 2 (12 Dec): fix those gaps, then retry with pass criteria written down before each drill.

What changed
🔹 Ada, the chatbot, got sign-in, per-user memory and a live model API
🔹 Health gate and automatic rollback after every deploy
🔹 Branch protection makes the secret scan mandatory
🔹 Kyverno refuses images not signed by my pipeline
🔹 Rows-only database login, plus a staging database and cache

Version 1 → version 2
• Load test: hit a dead port-forward → ran through the public URL; 5 of 1,504 requests failed during a node loss
• Alarms: never fired → fired on purpose, email within 2 minutes
• Unsigned images: never checked → refused at admission
• Staging: no data layer → caught a database fault dev and CI could not see

Nine drills: seven passed (one only after a fix), two partly proven. The failures are the interesting part:
1️⃣ My pod-exec alarm matched nothing. The filter looked for the audit verb "create"; newer kubectl is logged as "get".
2️⃣ My automatic rollback could never have run. A missing status function skipped it after a failed step.
3️⃣ ArgoCD showed Synced and Healthy while a post-sync check had failed. CI cannot see staging, so a person has to read ArgoCD.
4️⃣ My unsigned-image test was refused by Pod Security and a quota before Kyverno saw it. A denial only counts as evidence if you know which control denied it.

What I learned
• A detection you have never triggered should be assumed broken.
• A safety net you have never dropped anything into is a guess.
• Write the pass criteria first, and report the fails.

Not proven: node loss is not a zone outage, the edge is HTTP, GuardDuty needs a paid plan, and one cluster carries all three environments.

Version 2 AWS cost: about $[AMOUNT]. Torn down afterwards.

Brief from DevOps Shack, extended by me. I used AI assistance to scaffold code and docs.

Notes and reports: https://devopsavatar.github.io/chatbot-ai-docs/v2.html
Code: https://github.com/DevOpsAvatar/chatbot-ai-project

#DevOps #AWS #Kubernetes #DevSecOps #Terraform #GitOps
