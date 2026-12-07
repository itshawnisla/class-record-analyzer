import csv


def process(f, out):
    d = []
    for r in csv.DictReader(open(f)):
        q = (float(r["Quiz 1"]) / 20 * 50 + 50) * 0.4
        e = (float(r["Exam"]) / 100 * 50 + 50) * 0.6
        g = q + e
        if round(g) >= 75:
            res = "Passed"
        else:
            res = "Failed"
        d.append({"student_no": r["student_no"], "last_name": r["last_name"], "first_name": r["first_name"], "percent": g, "remark": res})
    w = open(out, "w")
    w.write("student_no,last_name,first_name,percent,remark\n")
    for x in d:
        w.write(x["student_no"] + "," + x["last_name"] + "," + x["first_name"] + "," + str(x["percent"]) + "," + x["remark"] + "\n")
    w.close()
    return d
