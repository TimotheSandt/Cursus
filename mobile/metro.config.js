// Metro : l'app importe les fonctions pures du site (frontend/src/lib) par l'alias @shared/*
// de tsconfig.json ; ce dossier, hors du projet, doit être surveillé.
const path = require("path");
const { getDefaultConfig } = require("expo/metro-config");

const config = getDefaultConfig(__dirname);
config.watchFolders = [...(config.watchFolders ?? []), path.resolve(__dirname, "../frontend/src/lib")];

module.exports = config;
