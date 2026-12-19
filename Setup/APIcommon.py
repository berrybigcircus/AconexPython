import json
from datetime import datetime
import pathlib
import pickle
import time
import warnings
from base64 import b64encode
from urllib.parse import urlencode
from xml.etree import ElementTree as ET
from xml.etree.ElementTree import Element

import pandas
import requests_cache
from DateTime import DateTime
from selenium.common import TimeoutException

from selenium import webdriver
from selenium.webdriver.edge.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.wait import WebDriverWait

session = requests_cache.CachedSession('test', expire_after=600, use_temp=True)

#For setting up
def basic_auth(username, password):
    token = b64encode(f'{username}:{password}'.encode('utf-8')).decode('ascii')
    return f'Basic {token}'

def jprint(obj):
    # create a formatted string of the Python JSON object
    text = json.dumps(obj, sort_keys=True, indent=4)
    print(text)

#API Requests
def getAPIResponse(url, headers, explanation, clear_cache : bool = False) -> str:
    if clear_cache:
        session.cache.clear()

    response = session.get(url, headers=headers)

    #validate get request
    if response.status_code != 200:
        print("There was an error %s. %d %s" % (explanation, response.status_code, response.reason))
        if response.text:
            errorxml = ET.fromstring(response.text)
            if errorxml:
                try:
                    print("{code}: {desc}".format(code=errorxml.find("ErrorCode").text, desc=errorxml.find("ErrorDescription").text))
                except:
                    pass

        return None
    return response.text

def getAPIFile(url, headers, explanation, cache=True):
    if cache:
        response = session.get(url, headers=headers)
    else:
        with session.cache_disabled():
            response = session.get(url, headers=headers)

    # validate get request
    if response.status_code != 200:
        if response.text:
            errorxml = ET.fromstring(response.text)
            code = errorxml.find("ErrorCode").text
            if code == "CANNOT_DOWNLOAD_EMPTY_DOCUMENT":
                print("File is placeholder, skipping...")
        else:
            print("There was an error %s. %d %s" % (explanation, response.status_code, response.reason))
        return None
    return response

def putAPIResponse(url, headers, body=None, explanation=""):
    if body is None:
        response = session.put(url, headers=headers)
    else:
        response = session.put(url, headers=headers, json=body)

    # validate request
    if response.status_code != 200 and response.status_code != 201:
        print("There was an error %s. %d %s" % (explanation, response.status_code, response.reason))

    return response

def postAPIResponse(url, headers, body=None, explanation="") -> str:
    if body is None:
        response = session.post(url, headers=headers)
    else:
        response = session.post(url, headers=headers, json=body)

    # validate request
    if response.status_code != 200 and response.status_code != 201:
        print("There was an error %s. %d %s" % (explanation, response.status_code, response.reason))
    else:
        print(response.status_code)

    return response.text

def postAPIFile(url, headers, files, explanation) -> str:
    response = session.post(url, headers=headers, files=files)

    # validate request
    if response.status_code != 200:
        print("There was an error %s. %d %s" % (explanation, response.status_code, response.reason))

    return response.text

#Specific functions
def convert_dtstr_to_str(dateResponseRaw : str, str_format : str) -> str:
    if dateResponseRaw:
        date = datetime.strptime(dateResponseRaw, "%Y-%m-%dT%H:%M:%S.%fZ")
        return datetime.strftime(date, str_format)

    else:
        return ""

def convert_datetime_to_str(date : datetime, str_format : str) -> str:
    if date:
        return datetime.strftime(date, str_format)
    else:
        return ""

#convert to standard  RFC3339 format
def convert_str_to_DateTime(dateResponseRaw : str) -> datetime:
    if dateResponseRaw:
        return datetime.strptime(dateResponseRaw, "%Y-%m-%dT%H:%M:%S.%fZ")
    else:
        return None

def indexInput(maxVal, allowedVals : list[str] = None) -> int | str | None:
    valid = False

    while valid == False:
        userInput = input("Enter i, or 'X' if none: ")

        if allowedVals: #separate list of possible input valves
            allowedValsLower = [v.casefold() for v in allowedVals]
            if userInput.casefold() in allowedValsLower:
                return userInput

        if userInput.upper() == "X":
            return None

        if not userInput.isdigit():
            print("Enter a number.")
            continue

        chosenIndex = int(userInput)
        if chosenIndex > maxVal or chosenIndex < 0:
            print("Enter a number between 0 and %d." % maxVal)
            continue

        return chosenIndex

#Take ET.Element, and return the text string for specified tag. Handle all errors
def et_findtagtext(element : ET.Element, tagname : str, is_optional : bool = False) -> str:
    if element is None:
        raise ValueError("Element not found.")

    tag = element.find(tagname)
    if tag is None:
        if is_optional: #don't fail, just return nothing
            return ""
        else:
            raise AttributeError("%s tag not found within element." % tagname)

    if tag.text is not None:
        return tag.text
    else:
        warnings.warn("Text for tag %s is empty." % tagname)
        return ""

def debug_element(element : ET.Element):
    print(f"{element.tag}")
    for child in element:
        print(f"    {child.tag}")


def putNoteInFirstQuestion(checklistJson, duplicateID=""): #put the id as a note in the first question of the inspection
    uniqueID: str = checklistJson["id"]
    firstItem : dict = {}
    isGroup: bool = False #whether in a group or not

    if len(checklistJson["items"]):
        firstItem = next(filter(lambda x: x["item_number"] == "1", checklistJson["items"]), None)
        isGroup = False
    if not firstItem:
        firstItem = [x for itemJson in checklistJson["groups"] for x in itemJson["items"] if x["item_number"] == "1"][0]
        isGroup = True

    assert firstItem

    # if not firstItem["response"]:
    #     return [], [] #add no comment if first box is empty

    currentComment = firstItem["note"]["comment"] + "\n" if firstItem["note"] else ""
    id = firstItem["id"]
    firstItem.clear()
    firstItem["id"] = id

    firstItem["comment"] = currentComment + "Unique ID: " + uniqueID #add ID to the note text
    if duplicateID != "": #if this checklist is a duplicate, add this into the comment as well
        firstItem["comment"] = firstItem["comment"] + "\nDuplicate of " + duplicateID

    if isGroup:
        groupJson = [{"id": checklistJson["groups"][0]["id"],
                     "items": firstItem}]

        return [], groupJson
    else:
        return firstItem, []

ORGFILTERENDS = ["Ltd", "Limited", "LLC", "LLP", "Inc", "Pty", "Pte", "Pvt", "Consulting", "(midlands)"]  # remove these from the organisation name when creating/searching for company mailing group
ORGFILTERSTARTS = ["The"]

def cleanOrgName(orgName : str) -> str:
    if not orgName:
        return ""

    orgName = orgName.translate(str.maketrans("", "", "()&,.-"))
    orgWords = orgName.split()  # split into words
    orgWords = orgWords if orgWords[0] not in ORGFILTERSTARTS else orgWords[1:]
    while orgWords[-1] in ORGFILTERENDS:
        orgWords = orgWords[:-1]

    return " ".join(orgWords)

def importLastRun(filename : str) -> datetime.datetime | None:
    print("Importing date from tracker at %s" % filename)
    #Get the date the tracker was last imported
    try:
        excelDataDF = pandas.read_excel(open(filename, 'rb'), sheet_name="ProjectInfo")

    except FileNotFoundError:
        print("File not found.")
        return None

    try:
        if type(excelDataDF.loc[0]["Date Generated"]) == str:
            return datetime.datetime.strptime(excelDataDF.loc[0]["Date Generated"], "%d/%m/%Y %H:%M")

        elif type(excelDataDF.loc[0]["Date Generated"]) == pandas.Timestamp():
            return excelDataDF.loc[0]["Date Generated"].to_pydatetime()

        else:
            raise Exception

    except:
        print("Could not parse ExportedData to get the Date last generated. Check the formatting of the file.")
        return None

def SelLogIn(config):
    options = Options()
    options.add_argument(r'--user-data-dir=C:\Temp\SeleniumProfile')

    options.add_argument("--remote-debugging-port=9222")
    driver = webdriver.Edge(options=options)

    driver.get("{env}/hub/i.html".format(env=config.env()))
    wait = WebDriverWait(driver, 60)

    try:
        WebDriverWait(driver, 5).until(lambda d: "login.microsoftonline.com" in d.current_url)
        config.logger.debug(driver.current_url)
    except TimeoutException:
        config.logger.debug(driver.current_url)
        # type email into first screen
        wait.until(EC.element_to_be_clickable((By.ID, "userName"))).send_keys("nicole.millinship@henrybrothers.co.uk")
        wait.until(EC.element_to_be_clickable((By.ID, "nextButton")))
        nextbutton = driver.find_element(By.ID, "nextButton")
        nextbutton.click()

    if config.env() == "https://uk1.aconex.co.uk":
        # Microsoft account selection
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "div[aria-label='Sign in with nicole.millinship@henrybrothers.co.uk work or school account.']"))).click()

        # account_tile = wait.until(EC.element_to_be_clickable((By.XPATH,f"//*[contains(text(), 'nicole.millinship@henrybrothers.co.uk')]")))
        # account_tile.click()

        # pick aconex account
        wait.until(EC.element_to_be_clickable((By.ID, config.project().getMyUserID()))).click()

    else:
        #Click 'I Agree'
        wait.until(EC.element_to_be_clickable((By.ID, '_oj1|text'))).click()

        #enter password
        wait.until(EC.element_to_be_clickable((By.ID, "ui-id-1"))).send_keys(config.getPass())

        #click sign in
        oj_btn = wait.until(EC.presence_of_element_located(
            (By.CSS_SELECTOR, "oj-button[data-testid='username-password-form-submit-btn']"))
        )
        inner_btn = wait.until(EC.element_to_be_clickable(
            (By.CSS_SELECTOR, "oj-button[data-testid='username-password-form-submit-btn'] button.oj-button-button"))
        )
        inner_btn.click()

    driver.get("{env}/hub/i.html".format(env=config.env()))
    cookies = driver.get_cookies()
    writeCookies(config, cookies)

    driver.quit()
    cj = {}
    for c in cookies:
        cj[c['name']] = c['value']

    return cookies, cj


def loadCookies(config):
    try:
        FOLDERPATH = config.project().folderroot
        file = open(FOLDERPATH + "\\Setup\\logincookies.pkl",
                    "rb")
        cookies = pickle.load(file) #dict(line.split(': ', 1) for line in file.read().splitlines())
        file.close()

        config.logger.info("Loaded cookies from logincookies.pkl")

        cj = {}
        for c in cookies:
            cj[c['name']] = c['value']
        return cookies, cj
    except FileNotFoundError:
        config.logger.error("Cookies not found. Please check the login cookies file.")
        return None, None


def writeCookies(config, cookies):
    FOLDERPATH = config.project().folderroot
    file = open(FOLDERPATH + "\\Setup\\logincookies.pkl",
                "wb")
    pickle.dump(cookies, file)
    file.close()
    config.logger.info("Cookies written to logincookies.pkl")


def getPages(headers: dict[str, str], parameters: dict[str, str], baseurl: str, explanation : str) -> list[Element]:
    parameters["page_number"] = "1"
    url = "{u}?{p}".format(u=baseurl, p=urlencode(parameters))

    xml = getAPIResponse(url, headers, explanation)

    searchXml = ET.fromstring(xml.strip()).findall('SearchResults/')
    totalPages: int = int(ET.fromstring(xml.strip()).get('TotalPages'))

    currentPageNum = 1
    while currentPageNum < totalPages:
        currentPageNum += 1
        parameters["page_number"] = str(currentPageNum)
        url = "{u}?{p}".format(u=baseurl, p=urlencode(parameters))
        xml = getAPIResponse(url, headers, explanation)
        searchXml.extend(ET.fromstring(xml.strip()).findall('SearchResults/'))

    return searchXml


def datetime_input() -> DateTime:
    while True:
        user_input = input("Enter rollback date and time (DD/MM/YYYY HH:MM): ")

        try:
            return DateTime.strptime(user_input, "%d/%m/%Y %H:%M")
        except ValueError:
            print("Invalid date/time. Please use DD/MM/YYYY HH:MM.")
