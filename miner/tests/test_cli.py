import json

from roleminer.cli import main


def test_generate_to_csv_then_mine_from_csv(tmp_path, capsys):
    assert main(["generate", "--users", "200", "--seed", "3", "--no-db",
                 "--csv-dir", str(tmp_path)]) == 0
    capsys.readouterr()
    assert (tmp_path / "grants.csv").exists()

    report = tmp_path / "report"
    assert main(["mine", "--csv", str(tmp_path / "grants.csv"), "--report-dir", str(report),
                 "--k-min", "4", "--k-max", "10"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["role_count"] == 8
    assert out["ari"] >= 0.85
    assert (report / "agglomerative-jaccard-summary.json").exists()
    assert (report / "agglomerative-jaccard-confusion.csv").exists()
