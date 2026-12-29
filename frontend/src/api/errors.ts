import type { ApiError } from '../types/api'

export const ERROR_MESSAGES_FR: Record<string, string> = {
  INVALID_INPUT:
    "La requête est mal formée (champ manquant, type incorrect, ou valeur non autorisée).",
  UNSUPPORTED_LANGUAGE: "Ce langage n'est pas pris en charge : seul Python est accepté.",
  CODE_TOO_LARGE: 'Le code dépasse la taille maximale autorisée (50 Ko).',
  TOOL_NOT_ALLOWED: "Un agent a demandé un outil qui n'est pas autorisé. La requête a été bloquée.",
  PROMPT_INJECTION_DETECTED:
    'Le contenu a été bloqué : une tentative de manipulation du modèle a été détectée.',
  SANDBOX_ERROR: "Le bac à sable d'exécution n'a pas pu démarrer ou a échoué.",
  MODEL_ERROR: "Le modèle n'a pas répondu ou a échoué.",
  INTERNAL_ERROR: "Une erreur interne inattendue s'est produite.",
  UNAUTHORIZED: "Le serveur exige une clé d'API : elle est absente ou invalide (voir frontend/README.md, section « Clé d'API »).",
  RATE_LIMITED: 'Trop de requêtes envoyées : attendez une minute avant de réessayer.',
  APPROVAL_EXPIRED: 'Cette validation a expiré (15 minutes sans décision) : relancez la demande.',
  APPROVAL_NOT_FOUND: 'Aucune validation en attente ne correspond à cet identifiant.',
  APPROVAL_ALREADY_DECIDED: 'Cette validation a déjà reçu une décision.',
  NETWORK_ERROR:
    "Impossible de contacter le serveur. Vérifiez qu'il est démarré et accessible à l'adresse configurée.",
}

export const APPROVAL_REASON_LABELS_FR: Record<string, string> = {
  injection_signal: 'Une phrase ressemblant à une attaque a été repérée dans le code envoyé.',
  suspicious_output: "La réponse du modèle a été jugée suspecte et a été écartée par une garde de sécurité.",
  devops_blocking: 'Un problème grave a été détecté dans le fichier DevOps analysé.',
  vulnerable_generated_code:
    "Le code produit par le modèle contient une faille de sécurité probable (chiffrement faible, vérification TLS désactivée, désérialisation dangereuse...). Relisez-le avant de l'utiliser.",
  unsafe_generated_code: 'Le code produit par le modèle contient une instruction dangereuse (exécution de commandes, réseau, eval...). Ne l\'exécutez pas sans l\'avoir relu.',
}

export function describeError(error: ApiError): string {
  return ERROR_MESSAGES_FR[error.code] ?? error.message
}

export function describeApprovalReason(reason: string): string {
  return APPROVAL_REASON_LABELS_FR[reason] ?? reason
}

export function networkError(message?: string): ApiError {
  return {
    code: 'NETWORK_ERROR',
    message: message ?? ERROR_MESSAGES_FR.NETWORK_ERROR,
  }
}
