import json
import re

from Setup.APIcommon import getAPIResponse, et_findtagtext, putAPIResponse
from Setup.Doc import searchForDoc, download_document, view_doc_metadata


class AconexPackage:
    def __init__(self, config, package_content, parent : AconexPackage = None):
        self.config: config.Config = config
        self.pid = package_content["hyperlink"].partition("packageid=")[2]
        self.pnumber = package_content["packageNumber"]
        self.title = package_content["title"]
        self.is_Open : bool = package_content["state"] == "OPEN"

        self._is_uptodate : bool | None = None
        self._revision : str | None = None
        self.documents : list[dict] | None = None

        self._relationships_loaded : bool = False
        self.Parent : AconexPackage = parent
        self.Children : list[AconexPackage] = []

        self.content = package_content
        self.related_link = get_href(package_content, "related-packages")

    def cleantitle(self) -> str:
        return sanitisefilename(self.title)

    def add_relationships(self, cache):
        if not self._relationships_loaded:
            if self.content.get("relatedPackages"): #if get_package_detail was ran to construct the package, it has the parent and children already
                rjson = self.content["relatedPackages"]
            else:
                rjson = get_related_packages(self.config, self.related_link)

            if not self.Parent:
                if rjson.get("parentPackage"):
                    parentid = rjson["parentPackage"]["packageId"]
                    if parentid in cache:
                        self.Parent = cache[parentid]
                    else:
                        self.Parent = AconexPackage(self.config, get_package_details(self.config, parentid))
                        cache[parentid] = self.Parent

            if rjson.get("childPackages"):
                for childjson in rjson["childPackages"]:
                    childid = childjson["packageId"]
                    if childid in cache:
                        self.Children.append(cache[childid])
                    else:
                        child = AconexPackage(self.config, get_package_details(self.config, childid), self)
                        self.Children.append(child)
                        cache[childid] = child

            self._relationships_loaded = True

    def is_root(self) -> bool:
        if not self._relationships_loaded:
            self.add_relationships({})
            #raise ValueError("Package relationships not loaded.")
        return self.Parent is None

    def has_children(self) -> bool:
        if not self._relationships_loaded:
            self.add_relationships({})
            #raise ValueError("Package relationships not loaded.")
        return len(self.Children) > 0

    def is_uptodate(self) -> bool:
        if self._is_uptodate is None:
            if not self.content.get("updatesAvailable"):
                self.content = get_package_details(self.config, self.pid)

            self._is_uptodate = self.content["updatesAvailable"] == "UP_TO_DATE"

        return self._is_uptodate

    def updated(self):
        self._is_uptodate = True

    def revision(self) -> str:
        if self._revision is None:
            if not self.content.get("revision"):
                self.content = get_package_details(self.config, self.pid)

            self._revision = self.content["revision"]

        return self._revision

    #get the ids of the documents in the package
    def get_documentids(self) -> list[str]:
        if self.documents is None:
            self.content = get_package_details(self.config, self.pid)
            if self.content.get("documents"):
                self.documents = self.content["documents"]
            else:
                self.documents = []
                return []

        docids = [doc["documentId"] for doc in self.documents]
        return docids


#packages API testing
def get_package_details(config, package_id):
    url = "{}/api/package-management/projects/{}/packages/{}".format(config.env(), config.project().projectID(), package_id)
    headers = {'Authorization': config.bearer()}

    response = getAPIResponse(url, headers, " listing the package details")
    return json.loads(response)

#get all packages on a project
def get_all_packages(config):
    url = "{}/api/package-management/projects/{}/packages".format(config.env(), config.project().projectID())
    headers = {'Authorization': config.bearer()}

    response = getAPIResponse(url, headers, " listing the packages of the project")
    return json.loads(response)

#list all package names
def list_all_packages(config):
    pjson = get_all_packages(config)

    package_cache : dict[str, AconexPackage] = {}
    for package_content in pjson["content"]:
        if not package_content["state"] == "OPEN":
            continue

        p = AconexPackage(config, package_content)
        package_cache[p.pid] = p

    for package in package_cache.values():
        package.add_relationships(package_cache)

    return package_cache

def output_packages(packages : list[AconexPackage], index_builder = [], indent : str = ""):
    for package in packages:
        index_builder.append(package)
        print("%s%d : %s - %s" % (indent, len(index_builder), package.pnumber, package.title))
        if package.has_children():
            index_builder = output_packages(package.Children, index_builder, indent + "   ")

    return index_builder


def get_href(data, rel):
    return next((link["href"] for link in data.get("links", []) if link.get("rel") == rel), None)


def get_related_packages(config, related_link):
    url = "{}{}".format(config.env(), related_link)
    headers = {'Authorization': config.bearer(),
               "Accept": "application/vnd.aconex.packages.v1+json"}
    response = getAPIResponse(url, headers, " listing the related packages")
    reljson = json.loads(response)
    return reljson

#get the status of the documents in the package (up to date / outdated)
def get_package_documents_status(config, package : AconexPackage):
    url = "{}/api/package-management/projects/{}/packages/{}/documents-status".format(config.env(), config.project().projectID(), package.pid)
    headers = {'Authorization': config.bearer(),
               "Accept": "application/vnd.aconex.packages.v1+json"}
    response = getAPIResponse(url, headers, " getting the package document's statuses")
    sjson = json.loads(response)
    return sjson


def update_package_documents(config, package: AconexPackage, include_children : bool = True):
    if package.is_uptodate():
        config.logger.info("Package %s is already up to date. No updates required" % package.title)

    else:
        sjson = get_package_documents_status(config, package)
        document_statuses = sjson["documents"]
        original_len = len(document_statuses)

        documents = [] #these are the documents to put into the package

        for document in document_statuses:
            status = pkge_doc_status_handler(document["updatesAvailable"])
            docid = document["documentId"]
            if status == "No Longer In Use":
                #remove document from package by not adding to documents list
                original_len -= 1
                continue

            if status == "Outdated":
                this_docid = document["documentId"]
                #get the tracking id so we can get the latest version
                searchterm = "id:{}".format(this_docid)
                return_fields = "docno,current,trackingid"
                #search register for the document
                docxml = searchForDoc(config, searchterm, return_fields, show_doc_history="True")
                tracking_id = et_findtagtext(docxml, "TrackingId", is_optional=False)
                #search the register for latest version under that tracking id
                searchterm = "trackingid:{}".format(tracking_id)
                docxml = searchForDoc(config, searchterm, return_fields, show_doc_history="False")

                latest_docid = docxml.get("DocumentId")

                docid = latest_docid

            documents.append({"documentId": docid})

        schema = {"title": package.title, #mandatory
                 "revision": package.revision(), #mandatory
                "documents": documents}

        assert original_len == len(documents)
        config.logger.debug("Updating package %s with %d documents" % (package.title, len(documents)))
        response = update_package_details(config, package, schema)
        if response.status_code == 201:
            package.updated() #mark as up to date
            package.documents = documents


    if include_children:
        for child_package in package.Children:
            update_package_documents(config, child_package, include_children)



def pkge_doc_status_handler(status_response : str) -> str:
    if not status_response:
        raise ValueError("No document status found in the json")

    elif status_response == "NO_LONGER_IN_USE_UPDATES":
        return "No Longer In Use"

    elif status_response == "UP_TO_DATE":
        return "Up to Date"

    else:
        return "Outdated"

#Update
def update_package_details(config, package, schema):
    url = "{}/api/package-management/projects/{}/packages/{}".format(config.env(),config.project().projectID(),package.pid)
    headers = {"Authorization": config.bearer(),
               "Accept": "application/vnd.aconex.packages.v1+json",
               "Content-Type": "application/vnd.aconex.packages.v1+json"}

    return putAPIResponse(url, headers, body=schema, explanation=" updating the package details")


def download_package(config, package, folderpath):
    # get document ids of documents in package
    docids = package.get_documentids()

    for docid in docids:
        filename = get_doc_filename(config, docid)
        download_document(config, docid, folderpath, filename)

#create the formatted filename for the document (Doc No - Title - rev)
def get_doc_filename(config, docid):
    #get doc metadata
    xml = view_doc_metadata(config, docid)
    docnumber = et_findtagtext(xml, "DocumentNumber", is_optional=False)
    title = et_findtagtext(xml, "Title", is_optional=False)
    rev = et_findtagtext(xml, "Revision", is_optional=False)
    if rev != "-":
        filename = "{}-{}-{}".format(docnumber, title, rev)
    else:
        filename = "{}-{}".format(docnumber, title)

    return sanitisefilename(filename)

def sanitisefilename(filename) -> str:
    sanitised = re.sub(r'[<>:"/\\|?*]', "", filename)
    sanitised = sanitised.rstrip(". ")
    return sanitised