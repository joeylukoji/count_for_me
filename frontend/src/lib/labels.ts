import type { Category } from "../api/types";

export const CATEGORY: Record<Category, string> = {
  veau: "Veau", genisse: "Génisse", taurillon: "Taurillon", vache: "Vache", taureau: "Taureau", adulte: "Adulte", inconnu: "Âge inconnu",
};
export const COW_STATUS = { actif: "Actif", vendu: "Vendu", mort: "Mort", perdu: "Perdu" } as const;
export const ID_STATUS: Record<string, string> = { non_identifie: "Non identifié", suggere: "Suggestion à valider", identifie: "Identifié" };
export const MISSION_STATUS = { creee: "Créée", en_cours: "En cours", terminee: "Terminée", erreur: "En erreur" } as const;
export const LOCALISATION: Record<string, string> = { estimee: "estimée", approximative: "approximative", inconnue: "inconnue" };
