# CLAUDE.md
Projet : Watt Detective (`ha-watt-detective`, domaine HA `watt_detective`), NILM pour Home Assistant.
- Objectif : (1) détecter la signature d'appareils à partir d'indicateurs d'activation (entités HA), (2) découvrir des appareils inconnus depuis un capteur de puissance général.
- Plan MVP : noyau Python indépendant de HA, testé sur un jeu public via NILMTK, puis intégration HA (config flow, entités).
- Existant à étudier avant de coder : ha-nilm (lgarciamarrero92/ha-nilm), WashData, NILMTK.
- Langue : code et commits en anglais, docs et échanges en français.
- Git : branches feature/<sujet>, commits conventionnels, jamais de commit direct sur main.
