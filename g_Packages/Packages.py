import json

from Setup.APIcommon import getAPIResponse, jprint

class AconexPackage:
    def __init__(self, config, package_content, parent : AconexPackage = None):
        self.config: config.Config = config
        self.pid = package_content["hyperlink"].partition("packageid=")[2]
        self.pnumber = package_content["packageNumber"]
        self.title = package_content["title"]
        self.is_Open : bool = package_content["state"] == "OPEN"

        self._relationships_loaded : bool = False
        self.Parent : AconexPackage = parent
        self.Children : list[AconexPackage] = []

        self.related_link = get_href(package_content, "related-packages")

    def add_relationships(self, cache):
        if not self._relationships_loaded:
            rjson = get_related_packages(self.config, self.related_link)
            if not self.Parent:
                if rjson.get("parentPackage"):
                    parentid = rjson["parentPackage"]["packageId"]
                    if parentid in cache:
                        self.Parent = cache[parentid]
                    else:
                        self.Parent = AconexPackage(self.config, get_package_details(self.config, parentid), cache)
                        cache[parentid] = self.Parent

            if rjson.get("childPackages"):
                for childjson in rjson["childPackages"]:
                    childid = childjson["packageId"]
                    if childid in cache:
                        self.Children.append(cache[childid])
                    else:
                        child = AconexPackage(self.config, get_package_details(self.config, childid), cache, self)
                        self.Children.append(child)
                        cache[childid] = child

            self._relationships_loaded = True

    def is_root(self) -> bool:
        if not self._relationships_loaded:
            raise AssertionError("Unknown package relationships")
        return self.Parent is None

    def has_children(self) -> bool:
        if not self._relationships_loaded:
            raise AssertionError("Unknown package relationships")
        return len(self.Children) > 0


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