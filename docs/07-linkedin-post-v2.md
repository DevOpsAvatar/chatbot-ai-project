# LinkedIn post, version 2 (contrasts version 1)

Version 1's post stays in `07-linkedin-post.md`. Fill `[AMOUNT]` only with the settled bill. Do not publish before the teardown check passes.

---

I built an AI chatbot platform on AWS and broke it on purpose. Then I rebuilt it, because my first write-up admitted things I had not proven.

Version 1 (8 December): a two-AZ platform on EKS, CloudFront and WAF, a signed-image pipeline with ArgoCD, and five break/fix drills. My own report said: the load test proved nothing, the threat alarms were never fired, the secret scanner passed for the wrong reason, and a bad release kept the pipeline green.

Version 2 (12 December): fix those gaps, then retry with pass criteria written down before each drill.

What changed
🔹 Ada, the chatbot, now has sign-in, per-user memory and a live model API
🔹 A post-deploy smoke check, a production health gate and automatic rollback
🔹 Branch protection that makes the secret scan mandatory
🔹 Kyverno refuses any image not signed by my pipeline
🔹 The app uses a rows-only database login; migrations run as a separate Job
🔹 Staging got its own database and cache, so data faults show up before production
🔹 Cluster autoscaling, and a script that proves logs reach CloudWatch

Version 1 vs version 2
• Load test: hit a dead port-forward → run through the public URL: 5 of 1,504 requests failed during a node loss
• Alarms: built, never fired → fired on purpose; the secret-read alarm and email came within 2 minutes
• Bad release: green pipeline → health gate and rollback exercised
• Unsigned images: signed, never checked → refused at admission
• Staging: no data layer → caught a database fault that dev and CI could not see

Nine drills: seven passed (one only after a fix), two are partly proven. The failures are the interesting part:
1️⃣ My pod-exec alarm matched nothing. The filter looked for the audit verb "create", but newer kubectl is recorded as "get". Only a real probe showed it.
2️⃣ My automatic rollback could never have run. A missing status function in the condition meant it was skipped after a failed step. Found when a revert exposed it, fixed before I relied on it.
3️⃣ ArgoCD showed Synced and Healthy while a post-sync check had failed. CI cannot see staging, so a person has to read ArgoCD before approving production.
4️⃣ My "unsigned image" test was refused by Pod Security and a resource quota before Kyverno ever saw it. A denial is only evidence if you know which control denied it.

What I learned
• A detection you have never triggered should be assumed broken.
• A safety net you have never dropped anything into is a guess.
• A green dashboard is not a passed check. Read the operation state.
• Write the pass criteria first, and report the fails. It is slower and far more credible.

What is still not proven: node loss is not a zone outage, the termination time was not recorded, the edge is HTTP, GuardDuty needs a paid plan, and one cluster still carries all three environments.

Total AWS usage for version 2: about $[AMOUNT]. Torn down and verified clean afterwards.

Brief from DevOps Shack, extended by me. I used AI assistance to scaffold code and docs.

Notes and reports: https://devopsavatar.github.io/chatbot-ai-docs/v2.html
Code and evidence: https://github.com/DevOpsAvatar/chatbot-ai-project

#DevOps #AWS #Kubernetes #DevSecOps #Terraform #GitOps #Kyverno #CloudEngineering
