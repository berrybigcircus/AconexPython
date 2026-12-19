import os

from Setup.APIcommon import indexInput
from Setup.Doc import download_document
from Setup.config import config
from g_Packages.Packages import list_all_packages, AconexPackage, output_packages, update_package_documents, \
    download_package, get_package_details, get_doc_filename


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

    #update package & subpackages with latest documents
    update_package_documents(config, selected_package, include_children=True)

    #download
    folderpath = config.project().getPackageDownloadPath()
    download_package_hierarchy(config, selected_package, folderpath)

#child_only = download only at the leaf level, not at each node
def download_package_hierarchy(config, package, folderpath):
    folderpath = os.path.join(folderpath, package.cleantitle())

    child_docids = get_descendant_docids(package)

    for docid in package.get_documentids():
        if docid not in child_docids:
            filename = get_doc_filename(config, docid)
            download_document(config, docid, folderpath, filename)

    for child_package in package.Children:
        download_package_hierarchy(config, child_package, folderpath)


def get_descendant_docids(package):
    docids = set()

    for child in package.Children:
        docids.update(child.get_documentids())
        docids.update(get_descendant_docids(child))

    return docids