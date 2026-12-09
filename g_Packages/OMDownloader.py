import os

from Setup.APIcommon import indexInput
from Setup.config import config
from g_Packages.Packages import list_all_packages, AconexPackage, output_packages, update_package_documents, \
    download_package, get_package_details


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
    #
    # selected_package = AconexPackage(config, get_package_details(config, "ebc5cfa9-3235-45a8-ae4e-c8b81b77a48f"))
    # selected_package.add_relationships({selected_package.pid: selected_package})

    #update package & subpackages with latest documents
    update_package_documents(config, selected_package, include_children=True)

    #download
    folderpath = config.project().getPackageDownloadPath()
    download_package_hierarchy(config, selected_package, folderpath)

def download_package_hierarchy(config, package, folderpath):
    folderpath = os.path.join(folderpath, package.cleantitle())
    if package.has_children():
        for child_package in package.Children:
            download_package_hierarchy(config, child_package, folderpath)

    else:
        download_package(config, package, folderpath)
