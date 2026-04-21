def log_retriever():
    while True:
        print('Log Retriever')
        print('0 - Выйти')
        id = input('Введите статик для поиска в админ логах: ')
        if id == '0':
            return
        a = [l for l in open('warehouse_admin_logs.txt',encoding='utf-8')]
        for i in range(0, len(a)):
            if id in a[i]:
                print('Найдено: ', a[i])
                i += 1
                while a[i] != '\n':
                    l = a[i].split(' ')
                    print(l)
                    i += 1