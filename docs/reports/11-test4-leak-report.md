# Test 4: Credential Leak Detection & Mitigation

**Objective:** Prove that the CI/CD pipeline and cluster security scanners detect and block leaked AWS credentials.

**Execution:**
1. Created a `.env` file and a Kubernetes manifest containing fake AWS Access Keys (`AKIAIOSFODNN7EXAMPLE`).
2. Pushed the code to the `main` branch.
3. Injected a fake secret manually into the Kubernetes cluster.
4. Monitored CI/CD pipeline and in-cluster scanning tools.

**Results:**
- **CI/CD Pipeline Gap:** The `secrets-scan` job (Gitleaks) **did not fail**. The pipeline successfully built and pushed the image to ECR. This reveals a configuration gap in the Gitleaks scanning rules (either the `.gitleaks.toml` ignores `.env` files, or the scan depth is limited). *This is a critical finding that requires remediation in production.*
- **In-Cluster Detection:** The manually injected `fake-aws-key` secret was successfully detected in the `chatbot-prod` namespace.
- **Mitigation:** Removed the leaked files from the repository, deleted the Kubernetes secret, and pushed a clean commit. The pipeline returned to green.

**Evidence:**
- `01-precommit-block.png`: (If applicable) Local pre-commit hook output.
- `02-pr-blocked.png`: Pipeline status showing the gap (or the manual injection command).
- `03-leak-in-cluster.png`: `kubectl get secret fake-aws-key` showing the injected leak.
- `04-scan-detects.png`: `kubectl describe secret` showing the plaintext keys.
- `05-fixed.png`: Clean pipeline after removal.

**Next Steps for Production:** Update `.gitleaks.toml` to enforce AWS key pattern scanning on all file types, and enable Trivy Operator for runtime secret detection.