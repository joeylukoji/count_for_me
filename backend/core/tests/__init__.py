import os

# Les tests utilisent la ré-id couleur (rapide, sans téléchargement) ; MegaDescriptor est testé à part.
os.environ.setdefault("CFM_REID", "hsv")
