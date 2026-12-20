import numpy as np
from sklearn.metrics import *
def met(yy,pr):
    h=(pr>=.5).astype(int);tn,fp,fn,tp=confusion_matrix(yy,h,labels=[0,1]).ravel()
    return dict(auc=roc_auc_score(yy,pr),ap_normal=average_precision_score(1-yy,1-pr),mcc=matthews_corrcoef(yy,h),bacc=balanced_accuracy_score(yy,h),rec=tp/(tp+fn),spec=tn/(tn+fp))
