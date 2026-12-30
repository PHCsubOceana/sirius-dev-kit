/* i18n.js — traduction des pages autonomes du Studio 360 pour Sirius.
   Projet independant d'explorations360, sans lien ni affiliation avec Hengbot.

   POURQUOI CE FICHIER
   L'interface principale (le paquet ui/) est bilingue depuis longtemps ; les
   pages autonomes servies a cote — Deambulation, Yeux, Perception, Tableau,
   Enchainements, Accueil — etaient restees en francais seul. Plutot que de
   recopier six fois le meme mecanisme, elles partagent celui-ci.

   COMMENT S'EN SERVIR DANS UNE PAGE
     <script src="/i18n.js"><\/script>           (avant le script de la page)

   (la barre oblique est echappee ci-dessus a dessein : une balise de fermeture
    ecrite en clair, meme dans un commentaire, refermerait le bloc si ce fichier
    etait un jour recopie DANS une page au lieu d'etre charge par src.)
     ...
     <h2 data-i18n="titre.visage">Visage</h2>     le texte du HTML est le repli
     <p data-i18n-html="intro">…<b>gras</b>…</p>  quand il y a du balisage
     <button data-i18n-attr="title:aide.theme">   pour un attribut
     ...
     S360.init({ fr:{...}, en:{...} }, () => { ... });

   La langue vient, dans l'ordre : du parametre ?lang= de l'URL, de la cle
   partagee `sirius.lang` du navigateur (la meme que l'interface principale),
   puis de la langue du navigateur. Un changement de langue dans un onglet est
   repercute dans les autres, y compris dans une page affichee en cadre.

   REGLE : le texte ecrit dans le HTML est le FRANCAIS et sert de repli. Une
   cle absente du dictionnaire n'efface donc jamais rien — elle laisse le
   francais en place. C'est volontaire : une traduction manquante doit se voir,
   pas faire disparaitre une phrase. */
(function (global) {
  "use strict";

  var CLE = "sirius.lang";
  var dico = { fr: {}, en: {} };
  var apresChangement = null;
  var replis = null;                 // textes d'origine du HTML, par element

  function lire() {
    var v = null;
    try {
      v = new URLSearchParams(location.search).get("lang") || localStorage.getItem(CLE);
    } catch (e) { /* navigation privee, cadre restreint : on retombe plus bas */ }
    if (v === "fr" || v === "en") return v;
    var n = (global.navigator && navigator.language || "fr").toLowerCase();
    return n.indexOf("en") === 0 ? "en" : "fr";
  }

  function trad(cle) {
    var L = S360.langue;
    if (dico[L] && Object.prototype.hasOwnProperty.call(dico[L], cle)) return dico[L][cle];
    if (dico.fr && Object.prototype.hasOwnProperty.call(dico.fr, cle)) return dico.fr[cle];
    return null;                     // inconnue : on laisse le repli du HTML
  }

  /* Memorise le HTML d'origine AVANT toute traduction : c'est lui le francais. */
  function memorise() {
    if (replis) return;
    replis = [];
    var sel = "[data-i18n],[data-i18n-html],[data-i18n-attr]";
    Array.prototype.forEach.call(document.querySelectorAll(sel), function (el) {
      replis.push({
        el: el,
        texte: el.textContent,
        html: el.innerHTML,
        attrs: el.getAttribute("data-i18n-attr")
          ? el.getAttribute("data-i18n-attr").split(",").reduce(function (a, p) {
              var n = p.split(":")[0].trim();
              a[n] = el.getAttribute(n);
              return a;
            }, {})
          : null
      });
    });
  }

  function applique() {
    memorise();
    document.documentElement.lang = S360.langue;
    replis.forEach(function (r) {
      var el = r.el, v;
      if (el.hasAttribute("data-i18n")) {
        v = trad(el.getAttribute("data-i18n"));
        el.textContent = (v === null && S360.langue === "fr") ? r.texte : (v === null ? r.texte : v);
      }
      if (el.hasAttribute("data-i18n-html")) {
        v = trad(el.getAttribute("data-i18n-html"));
        el.innerHTML = (v === null) ? r.html : v;
      }
      if (el.hasAttribute("data-i18n-attr")) {
        el.getAttribute("data-i18n-attr").split(",").forEach(function (p) {
          var m = p.split(":"), nom = m[0].trim(), cle = (m[1] || "").trim();
          var t = trad(cle);
          el.setAttribute(nom, t === null ? (r.attrs ? r.attrs[nom] : "") : t);
        });
      }
    });
    var b = document.getElementById("langue");
    if (b) {
      b.textContent = S360.langue === "fr" ? "EN" : "FR";
      b.setAttribute("title", S360.langue === "fr" ? "Switch to English" : "Passer en français");
    }
    if (typeof apresChangement === "function") apresChangement(S360.langue);
  }

  var S360 = {
    langue: "fr",

    /* t(cle) pour les textes construits en JavaScript.
       Le second argument est le repli, obligatoire en pratique : sans lui, une
       cle oubliee afficherait la cle elle-meme a l'utilisateur. */
    t: function (cle, repli) {
      var v = trad(cle);
      return v === null ? (repli === undefined ? cle : repli) : v;
    },

    /* charge(d) donne le dictionnaire et la langue SANS toucher au DOM. Une
       page l'appelle juste apres avoir defini son DICO, pour que tout
       S360.t() execute avant init() rende un texte et non une cle. Defaut de
       la v2.9.2 : la grille LED du tableau etait peinte avant init(), avec un
       dictionnaire vide, et huit cles brutes partaient a l'ecran. */
    charge: function (dictionnaire) {
      dico = dictionnaire || { fr: {}, en: {} };
      if (!dico.fr) dico.fr = {};
      if (!dico.en) dico.en = {};
      S360.langue = lire();
    },

    init: function (dictionnaire, rappel) {
      S360.charge(dictionnaire);
      apresChangement = rappel || null;
      applique();

      var b = document.getElementById("langue");
      if (b) b.onclick = function () { S360.bascule(); };

      /* Une autre page (ou l'interface principale) a change la langue. */
      global.addEventListener("storage", function (e) {
        if (e.key !== CLE) return;
        var n = lire();
        if (n !== S360.langue) { S360.langue = n; applique(); }
      });
    },

    bascule: function () {
      S360.langue = S360.langue === "fr" ? "en" : "fr";
      try { localStorage.setItem(CLE, S360.langue); } catch (e) { /* sans persistance */ }
      applique();
    }
  };

  global.S360 = S360;
})(window);
