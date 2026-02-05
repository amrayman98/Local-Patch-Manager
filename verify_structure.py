
import utils
import os
import tarfile
import tempfile
import shutil

def verify_structure():
    # Setup basic repo
    repo_root = os.getcwd()
    # Create fake source file
    os.makedirs(os.path.join(repo_root, "dummy_src"), exist_ok=True)
    src_file_path = os.path.join(repo_root, "dummy_src", "test.sql")
    with open(src_file_path, "w") as f:
        f.write("SELECT * FROM DUMMY;")
        
    patch_name = "P_TEST_NESTED_001"
    files = ["dummy_src/test.sql"]
    
    with tempfile.TemporaryDirectory() as temp_out:
        print(f"Generating package in {temp_out}")
        pkg_path = utils.create_complex_package(repo_root, patch_name, files, temp_out)
        print(f"Package created: {pkg_path}")
        
        # 1. Check Final File Name
        assert pkg_path.endswith(".tar.gz")
        
        # 2. Extract Outer
        with tarfile.open(pkg_path, "r:gz") as tar:
            members = tar.getnames()
            print(f"Outer contents: {members}")
            # Should contain exactly one inner .tar.gz
            assert len(members) == 1
            assert members[0] == f"{patch_name}.tar.gz"
            tar.extractall(temp_out)
            
        inner_pkg = os.path.join(temp_out, f"{patch_name}.tar.gz")
        
        # 3. Extract Inner
        with tarfile.open(inner_pkg, "r:gz") as tar:
            members = tar.getnames()
            print(f"Inner contents: {members}")
            # Should contain runtime.tar and meta-data.xml
            assert "runtime.tar" in members
            assert "meta-data.xml" in members
            tar.extractall(temp_out)
            
        # 4. Check Metadata Size
        meta_path = os.path.join(temp_out, "meta-data.xml")
        with open(meta_path, "r") as f:
            content = f.read()
            print(f"Metadata:\n{content}")
            assert "<tar-size>" in content
            assert "123456" not in content # Should be updated
            
        # 5. Check Runtime Tar
        runtime_tar = os.path.join(temp_out, "runtime.tar")
        with tarfile.open(runtime_tar, "r") as tar:
            members = tar.getnames()
            print(f"Runtime contents: {members}")
            # Should contain runtime/cust/01/INFENG/sql/test.sql (mapped from name)
            # Original file name was test.sql -> mapped to .../sql/test.sql
            expected_end = "runtime/cust/01/INFENG/sql/test.sql"
            found = any(m.endswith("sql/test.sql") for m in members)
            assert found
            
    print("VERIFICATION SUCCESSFUL: Structure matches requirements.")

if __name__ == "__main__":
    verify_structure()
