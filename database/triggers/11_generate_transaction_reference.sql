
SET SQLBLANKLINES ON;

CREATE OR REPLACE TRIGGER TRG_GENERATE_TXN_REFERENCE
BEFORE INSERT
ON TRANSACTIONS
FOR EACH ROW
BEGIN

    IF :NEW.TRANSACTION_REFERENCE IS NULL THEN

        :NEW.TRANSACTION_REFERENCE :=
            'TXN-' ||
            TO_CHAR(
                SYSTIMESTAMP AT TIME ZONE '+06:00',
                'YYYY'
            ) ||
            '-' ||
            LPAD(
                SEQ_TRANSACTION_REFERENCE.NEXTVAL,
                9,
                '0'
            );

    END IF;

END;
/
