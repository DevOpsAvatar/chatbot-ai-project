#!/usr/bin/env bash
# Installs the cluster platform tools. Run from the repo root after terraform apply.
set -euo pipefail
REGION=${REGION:-us-east-1}
CLUSTER=$(terraform -chdir=terraform output -raw cluster_name)
VPC_ID=$(terraform -chdir=terraform output -raw vpc_id)
ARGOCD_CHART=${ARGOCD_CHART:-10.20.4}
ESO_CHART=${ESO_CHART:-2.14.0}
LBC_CHART=${LBC_CHART:-3.6.2}

aws eks update-kubeconfig --region "$REGION" --name "$CLUSTER"
kubectl apply -f platform/namespaces.yaml

helm repo add eks https://aws.github.io/eks-charts
helm repo add external-secrets https://charts.external-secrets.io
helm repo add argo https://argoproj.github.io/argo-helm
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add autoscaler https://kubernetes.github.io/autoscaler
helm repo add kyverno https://kyverno.github.io/kyverno
helm repo update

helm upgrade --install aws-load-balancer-controller eks/aws-load-balancer-controller \
  -n kube-system --version "$LBC_CHART" --wait \
  --set clusterName="$CLUSTER" --set region="$REGION" --set vpcId="$VPC_ID"

helm upgrade --install external-secrets external-secrets/external-secrets \
  -n external-secrets --create-namespace --version "$ESO_CHART" --wait

kubectl apply -f platform/secret-store.yaml

helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  -n monitoring -f platform/monitoring-values.yaml --wait --timeout 10m

# Node autoscaling. CA_CHART / KYVERNO_CHART are optional pins: record the versions helm list prints.
helm upgrade --install cluster-autoscaler autoscaler/cluster-autoscaler -n kube-system \
  ${CA_CHART:+--version "$CA_CHART"} -f platform/autoscaler-values.yaml \
  --set autoDiscovery.clusterName="$CLUSTER" --set awsRegion="$REGION" --wait

# Signed-image check. Installed BEFORE ArgoCD so the first app pods are already verified.
helm upgrade --install kyverno kyverno/kyverno -n kyverno --create-namespace \
  ${KYVERNO_CHART:+--version "$KYVERNO_CHART"} -f platform/kyverno-values.yaml --wait --timeout 10m
kubectl apply -f platform/kyverno-policy.yaml

helm upgrade --install argocd argo/argo-cd -n argocd --create-namespace --version "$ARGOCD_CHART" --wait

helm list -A
