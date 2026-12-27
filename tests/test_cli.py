import hashlib,json,os,pathlib,subprocess,sys,tempfile,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
SCRIPT=ROOT/".agents/skills/build-reproducibility-audit/scripts/audit.py"
class TestCLI(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=pathlib.Path(self.tmp.name)
        self.a=self.root/"a";self.b=self.root/"b"
        self.a.mkdir();self.b.mkdir()
        for d in (self.a,self.b):
            f=d/"data";f.write_bytes(b"hello");f.chmod(0o644)
    def tearDown(self):
        self.tmp.cleanup()
    def run_cli(self,*args,code=0,a=None,b=None):
        r=subprocess.run([sys.executable,str(SCRIPT),str(a or self.a),str(b or self.b),*args],
                         capture_output=True,text=True,timeout=10)
        self.assertEqual(r.returncode,code,r.stderr+r.stdout)
        return json.loads(r.stdout)
    def test_identical_and_digest_independent(self):
        r=self.run_cli()
        self.assertEqual(r,self.run_cli())
        entries=r["baseline"]["entries"]
        self.assertEqual(entries["data"]["sha256"],hashlib.sha256(b"hello").hexdigest())
        canonical=json.dumps(entries,sort_keys=True,ensure_ascii=True,separators=(",",":")).encode()
        self.assertEqual(hashlib.sha256(canonical).hexdigest(),r["baseline"]["manifest_sha256"])
        self.assertEqual(r["baseline"],r["candidate"])
    def test_content_change_same_size(self):
        (self.b/"data").write_bytes(b"world")
        r=self.run_cli(code=1)
        self.assertEqual(r["changed"],[{"path":"data","fields":["sha256"]}])
    def test_size_change(self):
        (self.b/"data").write_bytes(b"world!")
        self.assertEqual(self.run_cli(code=1)["changed"][0]["fields"],["sha256","size"])
    def test_missing_and_extra(self):
        (self.b/"data").rename(self.b/"new")
        r=self.run_cli(code=1)
        self.assertEqual((r["missing"],r["extra"]),(["data"],["new"]))
    def test_mode_change(self):
        (self.b/"data").chmod(0o755)
        self.assertEqual(self.run_cli(code=1)["changed"][0]["fields"],["mode"])
    def test_empty_directory_detected(self):
        (self.a/"empty").mkdir()
        self.assertEqual(self.run_cli(code=1)["missing"],["empty"])
    def test_type_change(self):
        (self.b/"data").unlink();(self.b/"data").mkdir()
        self.assertIn("type",self.run_cli(code=1)["changed"][0]["fields"])
    def test_timestamp_ignored(self):
        os.utime(self.a/"data",(10000,10000))
        self.assertEqual(self.run_cli()["status"],"MATCH")
    def test_directory_mode(self):
        for d in (self.a,self.b): (d/"sub").mkdir()
        (self.a/"sub").chmod(0o700);(self.b/"sub").chmod(0o755)
        self.assertEqual(self.run_cli(code=1)["changed"],[{"path":"sub","fields":["mode"]}])
    def test_symlink_entry_rejected(self):
        (self.b/"alias").symlink_to(self.a/"data")
        self.assertIn("unsupported",self.run_cli(code=2)["reason"])
    def test_fifo_rejected(self):
        os.mkfifo(self.a/"fifo")
        self.assertIn("unsupported",self.run_cli(code=2)["reason"])
    def test_root_symlink_rejected(self):
        s=self.root/"alias";s.symlink_to(self.a,target_is_directory=True)
        self.assertEqual(self.run_cli(code=2,a=s)["status"],"INVALID")
    def test_ancestor_symlink_rejected(self):
        (self.a/"sub").mkdir();s=self.root/"alias";s.symlink_to(self.a,target_is_directory=True)
        self.assertEqual(self.run_cli(code=2,a=s/"sub")["status"],"INVALID")
    def test_same_root(self):
        self.assertIn("distinct",self.run_cli(code=2,b=self.a)["reason"])
    def test_nested_root(self):
        (self.a/"sub").mkdir()
        self.assertIn("non-overlapping",self.run_cli(code=2,b=self.a/"sub")["reason"])
    def test_byte_limit(self):
        self.assertIn("byte limit",self.run_cli("--max-bytes","4",code=2)["reason"])
        self.assertEqual(self.run_cli("--max-bytes","5")["status"],"MATCH")
    def test_entry_limit(self):
        (self.a/"another").touch()
        self.assertIn("entry limit",self.run_cli("--max-entries","1",code=2)["reason"])
    def test_depth_limit(self):
        (self.a/"sub").mkdir();(self.a/"sub"/"new").touch()
        self.assertIn("depth limit",self.run_cli("--max-depth","1",code=2)["reason"])
    def test_limits_validate(self):
        self.assertIn("positive",self.run_cli("--max-depth","0",code=2)["reason"])
    def test_missing_root(self):
        r=self.run_cli(code=2,a=self.root/"missing")
        self.assertEqual(r["status"],"INVALID")
        self.assertNotIn(str(self.root),r["reason"])
    def test_no_regular_artifacts(self):
        (self.a/"data").unlink();(self.b/"data").unlink()
        self.assertIn("no regular",self.run_cli(code=2)["reason"])
    def test_zero_bytes_not_empty_tree(self):
        (self.a/"data").write_bytes(b"");(self.b/"data").write_bytes(b"")
        self.assertEqual(self.run_cli()["baseline"]["regular_files"],1)
    def test_newline_name(self):
        for d in (self.a,self.b):
            f=d/"name\nline";f.write_bytes(b"x")
        self.assertIn("name\nline",self.run_cli()["baseline"]["entries"])
    def test_no_write_to_inputs(self):
        before={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in (self.a/"data",self.b/"data")}
        self.run_cli()
        self.assertEqual(before,{p:(p.read_bytes(),p.stat().st_mtime_ns) for p in before})
if __name__=="__main__":unittest.main()
