import os
import sys
import tempfile
from datetime import date
from pathlib import Path
from unittest import TestCase, mock

from investigacion.models import AcademicResult
from investigacion.orx import OrxReader


DOI = '10.1038/419448a'
HEADER = f'# Paper\nAuthors: A\nDOI: https://doi.org/{DOI}\n'
BODY = '  Evidencia de formación.\n\nOtro párrafo.  \n'


def paper(**ids):
    return AcademicResult(
        title='PRIVATE', source='index', source_url='https://example.org/PRIVATE',
        retrieval_date=date(2026, 1, 1), **ids,
    )


class OrxReaderTests(TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.binary = self.root / 'fake orx'
        self.marker = self.root / 'called'
        self.reader = OrxReader(str(self.binary))

    def fake(self, script):
        self.binary.write_text(
            f'#!{sys.executable} -I\n'
            'import os, sys, time\n'
            'from pathlib import Path\n'
            f'Path({str(self.marker)!r}).write_text(os.getcwd())\n'
            + script
        )
        self.binary.chmod(0o700)

    def test_doi_only_sends_id_in_private_environment_and_preserves_body(self):
        output = HEADER + 'PDF: https://example.org/paper.pdf\n\n' + BODY
        self.fake(
            f'assert sys.argv[1:] == ["paper", "{DOI}", "--source", "openalex", "--full"]\n'
            'assert os.getenv("TEST_PRIVATE") is None\n'
            'assert os.getcwd() == os.environ["HOME"] == os.environ["TMPDIR"]\n'
            'assert not os.stat(".").st_mode & 0o077\n'
            'assert not os.listdir() and not sys.stdin.read()\n'
            f'sys.stdout.buffer.write({output.encode()!r})'
        )
        with mock.patch.dict(os.environ, TEST_PRIVATE='PRIVATE'):
            self.assertEqual(self.reader(paper(doi=DOI)), ('resumen', BODY))
        self.assertFalse(Path(self.marker.read_text()).exists())

    def test_pubmed_with_full_link_is_still_abstract(self):
        self.fake(
            'assert sys.argv[1:] == ["paper", "123", "--source", "pubmed", "--full"]\n'
            'print("# Paper\\nPubMed: https://pubmed.ncbi.nlm.nih.gov/123/\\n"'
            '      "DOI: https://doi.org/10.1234/a\\nFull text: https://example.org\\n\\nAbstract.")'
        )
        self.assertEqual(self.reader(paper(pmid='123')), ('resumen', 'Abstract.\n'))

    def test_no_execution_for_untrusted_arguments_or_relative_binary(self):
        self.fake('raise SystemExit(1)')
        for ids in ({}, {'pmid': '-1'}, {'pmid': '1\n'}, {'doi': '10.1234/../path'},
                    {'doi': DOI + '?PRIVATE'}, {'doi': DOI + ' --help'}, {'doi': '/tmp/x'}):
            with self.subTest(ids=ids):
                self.assertIsNone(self.reader(paper(**ids)))
        with self.assertRaises(ValueError):
            OrxReader('orx')
        self.assertFalse(self.marker.exists())

    def test_no_evidence_from_missing_binary_metadata_or_invalid_outputs(self):
        result = paper(doi=DOI)
        self.assertIsNone(self.reader(result))
        for output in ('', HEADER, HEADER + '\n  ', HEADER + '\n(No abstract available from OpenAlex.)',
                       HEADER.replace(DOI, DOI + '1') + '\nText', HEADER + HEADER + '\nText',
                       HEADER + '\nText\x00', 'Error\n\nText', HEADER + '\nPDF: https://example.org'):
            with self.subTest(output=output):
                self.fake(f'sys.stdout.write({output!r})')
                self.assertIsNone(self.reader(result))
        self.fake('print("# Paper\\nPubMed: https://pubmed.ncbi.nlm.nih.gov/123/\\n\\n"'
                  '      "(No abstract available from PubMed.)")')
        self.assertIsNone(self.reader(paper(pmid='123')))

    def test_process_errors_invalid_encoding_size_and_timeout_discard_valid_prefix(self):
        prefix = f'sys.stdout.write({HEADER + chr(10) + BODY!r}); sys.stdout.flush()\n'
        for ending in ('sys.exit(1)', 'sys.stdout.buffer.write(b"\\xff")', 'print("x" * 2000000)'):
            with self.subTest(ending=ending):
                self.fake(prefix + ending)
                self.assertIsNone(self.reader(paper(doi=DOI)))
        self.fake(prefix + 'time.sleep(5)')
        with mock.patch('investigacion.orx.TIMEOUT_SECONDS', 0.4):
            self.assertIsNone(self.reader(paper(doi=DOI)))
        self.assertFalse(Path(self.marker.read_text()).exists())
