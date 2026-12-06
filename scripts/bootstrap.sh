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
helm repo update

helm upgrade --install aws-load-balancer-controller eks/aws-load-balancer-controller \
  -n kube-system --version "$LBC_CHART" --wait \
  --set clusterName="$CLUSTER" --set region="$REGION" --set vpcId="$VPC_ID"

helm upgrade --install external-secrets external-secrets/external-secrets \
  -n external-secrets --create-namespace --version "$ESO_CHART" --wait

kubectl apply -f platform/secret-store.yaml

helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  -n monitoring -f platform/monitoring-values.yaml --wait --timeout 10m

helm upgrade --install argocd argo/argo-cd -n argocd --create-namespace --version "$ARGOCD_CHART" --wait

helm list -A
