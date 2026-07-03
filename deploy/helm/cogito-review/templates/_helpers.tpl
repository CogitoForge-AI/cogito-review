{{/*
Expand the name of the chart.
*/}}
{{- define "cogito-review.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Create a default fully qualified app name.
*/}}
{{- define "cogito-review.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{- define "cogito-review.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "cogito-review.labels" -}}
helm.sh/chart: {{ include "cogito-review.chart" . }}
{{ include "cogito-review.selectorLabels" . }}
{{- if .Chart.AppVersion }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{- define "cogito-review.selectorLabels" -}}
app.kubernetes.io/name: {{ include "cogito-review.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{- define "cogito-review.appImage" -}}
{{- printf "%s:%s" .Values.images.app.repository .Values.images.app.tag }}
{{- end }}

{{- define "cogito-review.agentImage" -}}
{{- printf "%s:%s" .Values.images.agent.repository .Values.images.agent.tag }}
{{- end }}

{{- define "cogito-review.operatorImage" -}}
{{- printf "%s:%s" .Values.images.operator.repository .Values.images.operator.tag }}
{{- end }}

{{- define "cogito-review.databaseUrl" -}}
{{- printf "postgresql://%s:%s@postgres.%s.svc:5432/%s?sslmode=disable" .Values.postgres.user .Values.postgres.password .Values.namespace .Values.postgres.database }}
{{- end }}

{{- define "cogito-review.redisUrl" -}}
{{- printf "redis://redis.%s.svc:6379/0" .Values.namespace }}
{{- end }}

{{- define "cogito-review.agentCallbackUrl" -}}
{{- printf "http://cogito-review-api.%s.svc:8000/api/v1/agent/review-events" .Values.namespace }}
{{- end }}
