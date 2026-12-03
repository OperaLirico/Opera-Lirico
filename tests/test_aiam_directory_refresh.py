import unittest

from refresh_italian_music_network_seeds import merge_members, parse_aiam_directory


class AiamDirectoryRefreshTests(unittest.TestCase):
    def test_parses_region_then_member_anchor_pairs_and_city(self):
        html = """
        <a>Piemonte</a><h6><a href="/socio/academia-montis-regalis-cn">Academia Montis Regalis, Mondovì</a></h6>
        <a>Emilia Romagna</a><h6><a>Accademia Bizantina Orchestra, Ravenna</a></h6>
        <a>Valle D'Aosta</a><h6><a>Amici della Musica</a></h6>
        """
        # Lower the safety threshold only by testing the parser's extracted pattern
        # through a realistic repeated directory fixture.
        html = html + "".join(
            f"<a>Veneto</a><h6><a>Associazione Musicale {i}, Padova</a></h6>" for i in range(100)
        )
        html += "<a>36 East 20th Street</a><a>aiam-musica@pec.it</a>"
        html += "<a>Veneto</a><h6><a>Via della Giuliana</a></h6>"
        html += "<h6><a>Per saperne di più su questi scopi</a></h6>"
        html += "<h6><a>Personalizza consenso</a></h6><h6><a>{title}</a></h6>"
        html += "<h6><a>Umbria</a></h6><h6><a>Antecedente Stagione Concertistica</a></h6>"
        rows = parse_aiam_directory(html)
        self.assertEqual(rows[0]["region"], "Piemonte")
        academia = next(row for row in rows if row["name"] == "Academia Montis Regalis")
        self.assertEqual(academia["directory_profile_url"], "https://www.aiam-musica.it/socio/academia-montis-regalis-cn")
        self.assertTrue(any(row["name"] == "Academia Montis Regalis" and row["city"] == "Mondovì" for row in rows))
        self.assertTrue(any(row["region"] == "Emilia-Romagna" for row in rows))
        self.assertTrue(any(row["region"] == "Valle d'Aosta" for row in rows))
        self.assertFalse(any(
            "East 20th" in row["name"] or "@" in row["name"] or
            row["name"] in {"Via della Giuliana", "Per saperne di più su questi scopi", "Personalizza consenso", "{title}", "Umbria", "Antecedente Stagione Concertistica"}
            for row in rows
        ))

    def test_refuses_partial_or_changed_directory_markup(self):
        with self.assertRaises(ValueError):
            parse_aiam_directory("<a>Piemonte</a><a>One Member, Torino</a>")

    def test_merge_retains_curated_sources_and_review_progress(self):
        existing = [
            {"name": "Konzert Opera Florence", "region": "Toscana", "city": "Firenze",
             "directory": "AIAM", "discovery_status": "queried"},
            {"name": "Confederazione Lirica Member", "region": "Veneto", "city": "Verona",
             "directory": "Confederazione Lirica"},
            {"name": "36 East 20th Street", "region": "Emilia-Romagna", "directory": "AIAM"},
            {"name": "aiam-musica@pec.it", "region": "Lazio", "directory": "AIAM"},
        ]
        discovered = [
            {"name": "Konzert Opera Florence", "region": "Toscana", "city": "Firenze",
             "directory": "AIAM", "discovery_status": "seeded_not_yet_queried"},
            {"name": "New Member", "region": "Lazio", "city": "Roma", "directory": "AIAM"},
        ]
        merged = merge_members(existing, discovered)
        self.assertEqual(len(merged), 3)
        florence = next(row for row in merged if row["name"] == "Konzert Opera Florence")
        self.assertEqual(florence["discovery_status"], "queried")
        self.assertIn("AIAM", florence["directories"])
        self.assertTrue(any(row["directory"] == "Confederazione Lirica" for row in merged))
        self.assertFalse(any("@" in row["name"] or "East 20th" in row["name"] for row in merged))


if __name__ == "__main__":
    unittest.main()
