from Setup.APIcommon import indexInput
from Setup.config import config
from g_Packages.Packages import list_all_packages, AconexPackage, output_packages


def main():
    packages : dict[str, AconexPackage] = list_all_packages(config)
    root_packages = [p for p in packages.values() if p.is_root()]
    packages_ordered = output_packages(root_packages)

    allowed_vals = [p.pnumber for p in packages_ordered]
    package_index = indexInput(len(packages_ordered), allowed_vals)

    if package_index in allowed_vals:
        selected_package = [p for p in packages_ordered if p.pnumber == package_index][0]
    elif type(package_index) == int:
        selected_package = [p for p in packages_ordered][package_index-1]
    else:
        raise LookupError("No package selected.")

    print(selected_package.pnumber)