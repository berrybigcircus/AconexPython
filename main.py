from Setup import UK1setup, EAsetup, Mail
from Setup.config import init, config
from Setup.getAllProjects import getAllProjects
from a_Directory import Directory
from b_Workflow import WorkflowComments, IRS
from c_Field import exporting, IssuesPhotos, inspectionPDF
from d_Mail.Import import OutlookChecker
#from d_Mail.Import import ImportFromExcel, OutlookChecker
from d_Mail.RFIs import RFITracker
from d_Mail.NEC_EWN import NEC_EWN
from e_DocUpdating import RelatedItems

import time

from g_Packages import Packages, OMDownloader


def getProjects():
    init(UK1setup.bearer, UK1setup.env, debug=None)  # No project
    getAllProjects.main()

def directoryMain(createdirectory : bool = False):

    if createdirectory:
        Directory.createProjectDirectory()
    else:
        Directory.main()


def WFCommsMain():
    WorkflowComments.main(inputUseTextFile="n", forceAll=False)
    #IRS.main()
    #WorkflowComments.main(inputUseTextFile=input("Generate from docsList.txt? (Y/N): ").lower())

def fieldMain():
    #Export data (WIP)
    #exporting.main(EAsetup.bearer, "https://ea1.aconex.com")  # pass in environment, for urls

    #Inspection PDF Creator
    #inspectionPDF.main(EAsetup.bearer, "https://ea1.aconex.com")

    #Issues Photos
    #IssuesPhotos.downloadFieldPhotos()
    IssuesPhotos.uploadFieldPhotos()

def docMain():
    RelatedItems.main()

def MailMain():
    #RFITracker.test()
    RFITracker.main()
    #RFITracker.sendDraft(config, "https://ea1.aconex.com/hub/index.html?mainTarget=%2Frsrc%2F20250422.1347%2Fen_AU_DOC%2Fmail%2Fview%2Findex.html%23%2F1879048648%2F1880257357")
    #RFITracker.uploadRFITracker(r"C:\Users\nicole.millinship\PycharmProjects\AconexPython\d_Mail\RFIs\Trackers\MTP - RFI Tracker.xlsx")
    #NEC_EWN.main()
    #ImportFromExcel.main(False)
    #OutlookChecker.main()

def PackagesMain():
    OMDownloader.main()
#run
def main():
    #getProjects()

    #INIT
    #init(EAsetup.bearer, EAsetup.env, debug=["HB Test", "1879048648", "HBT"]) #HB Test project
    # config.setPass(EAsetup.password)
    #init(UK1setup.bearer, UK1setup.env, debug=["DfE Wisbech Free School", "268454433", "FS1018"]) #Wisbech
    #init(UK1setup.bearer, UK1setup.env, debug=["Stechford Police","268456391", "SPR"]) #Stechford
    #init(UK1setup.bearer, UK1setup.env, debug=["NUHT Community Diagnostics Centre", "268456728", "CDC"]) #CDC
    #init(UK1setup.bearer, UK1setup.env, debug=["MTP", "268457782", "MTP"])
    init(UK1setup.bearer, UK1setup.env, debug=["TWZ", "268456598", "Twycross Zoo"])
    #init(UK1setup.bearer, UK1setup.env, debug=["MFS", "268457126", "RAF Marham"])
    #init(UK1setup.bearer, UK1setup.env, debug=[]) #Select project

    #RUN
    #directoryMain(createdirectory=True)
    PackagesMain()
    #WFCommsMain()
    #fieldMain()
    # docMain()
    #MailMain()
    #mojRFIs()

    config.logger.info("Ran in %.2f seconds" % (time.time() - start_time))

start_time = time.time()
main()